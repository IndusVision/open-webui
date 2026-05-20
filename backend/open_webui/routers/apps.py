import logging
import json
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from open_webui.constants import ERROR_MESSAGES
from open_webui.internal.db import get_session
from open_webui.models.apps import AppForm, AppModel, AppRunModel, Apps, AppUpdateForm
from open_webui.models.files import Files
from open_webui.utils.chat import generate_chat_completion
from open_webui.utils.auth import get_admin_user, get_verified_user

log = logging.getLogger(__name__)

router = APIRouter()


class ATSResumeInput(BaseModel):
    id: Optional[str] = None
    name: str
    content: Optional[str] = None


class ATSAnalysisForm(BaseModel):
    job_description: str
    model_id: Optional[str] = None
    resumes: list[ATSResumeInput] = Field(default_factory=list)
    allow_fallback: bool = False


def _get_app_for_user(app_id: str, user, db: Session) -> AppModel:
    Apps.ensure_default_app(user.id, db=db)
    app = Apps.get_app_by_id(app_id, db=db)
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)
    if user.role != 'admin' and not app.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ERROR_MESSAGES.UNAUTHORIZED)
    return app


def _extract_completion_content(response) -> str:
    if isinstance(response, JSONResponse):
        body = response.body.decode('utf-8') if response.body else '{}'
        response = json.loads(body)

    if not isinstance(response, dict):
        return ''

    choices = response.get('choices') or []
    if choices:
        message = choices[0].get('message') or {}
        return message.get('content') or choices[0].get('text') or ''

    return response.get('message', {}).get('content') or response.get('content') or ''


def _parse_json_response(content: str) -> Optional[dict]:
    if not content:
        return None

    cleaned = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip(), flags=re.IGNORECASE | re.MULTILINE)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', cleaned, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


def _clean_text(value: Optional[str], limit: int = 16000) -> str:
    if not value:
        return ''
    return re.sub(r'\s+', ' ', value).strip()[:limit]


def _as_table_text(value, fallback: str = '') -> str:
    if value is None:
        return fallback
    if isinstance(value, list):
        return ', '.join(str(item).strip() for item in value if str(item).strip()) or fallback
    if isinstance(value, dict):
        return ', '.join(f'{key}: {item}' for key, item in value.items()) or fallback
    return str(value).strip() or fallback


def _normalize_ats_result(result: dict) -> dict:
    raw_candidates = result.get('candidates') if isinstance(result, dict) else []
    if not isinstance(raw_candidates, list):
        raw_candidates = []

    normalized_candidates = []
    for index, candidate in enumerate(raw_candidates, start=1):
        if not isinstance(candidate, dict):
            continue

        score = candidate.get('score', 0)
        try:
            score = int(float(score))
        except (TypeError, ValueError):
            score = 0

        normalized_candidates.append(
            {
                'rank': index,
                'name': _as_table_text(candidate.get('name'), f'Candidate {index}'),
                'role': _as_table_text(candidate.get('role'), 'Uploaded resume'),
                'score': max(0, min(100, score)),
                'strengths': _as_table_text(candidate.get('strengths'), 'No clear strengths returned by model'),
                'gaps': _as_table_text(candidate.get('gaps'), 'No clear gaps returned by model'),
                'action': _as_table_text(candidate.get('action'), 'Review candidate details'),
            }
        )

    return {
        'candidates': normalized_candidates,
        'summary': _as_table_text(result.get('summary'), 'Analysis completed. Review each candidate before making a decision.'),
    }


def _sanitize_ats_result(result: dict) -> dict:
    if not isinstance(result, dict):
        return {'candidates': [], 'summary': ''}

    return {
        'candidates': result.get('candidates') if isinstance(result.get('candidates'), list) else [],
        'summary': _as_table_text(result.get('summary'), 'Analysis completed. Review each candidate before making a decision.'),
    }


def _keywords(text: str) -> list[str]:
    stop_words = {
        'and',
        'are',
        'for',
        'from',
        'have',
        'job',
        'lead',
        'the',
        'this',
        'with',
        'years',
    }
    words = re.findall(r'[A-Za-z][A-Za-z+#.-]{2,}', text.lower())
    return [word for word in words if word not in stop_words]


def _fallback_analysis(job_description: str, resumes: list[dict]) -> dict:
    jd_keywords = _keywords(job_description)
    weighted = list(dict.fromkeys(jd_keywords))[:18]
    candidates = []

    for index, resume in enumerate(resumes, start=1):
        content = resume.get('content') or ''
        resume_words = set(_keywords(content))
        matches = [word for word in weighted if word in resume_words]
        missing = [word for word in weighted if word not in resume_words]
        score = min(96, max(42, int(48 + (len(matches) / max(len(weighted), 1)) * 48)))
        name = re.sub(r'[_-]+', ' ', resume.get('name', f'Candidate {index}')).rsplit('.', 1)[0].strip()

        candidates.append(
            {
                'rank': index,
                'name': name or f'Candidate {index}',
                'role': 'Uploaded resume',
                'score': score,
                'strengths': ', '.join(matches[:4]) if matches else 'Resume content available',
                'gaps': ', '.join(missing[:3]) if missing else 'No major keyword gaps',
                'action': 'Advance' if score >= 80 else 'View',
            }
        )

    candidates = sorted(candidates, key=lambda item: item['score'], reverse=True)
    for index, candidate in enumerate(candidates, start=1):
        candidate['rank'] = index

    top = candidates[0]['name'] if candidates else 'The strongest candidate'
    return {
        'candidates': candidates,
        'summary': (
            f'{top} is currently the strongest match based on overlap with the job description. '
            'Review the gaps before making a final hiring decision.'
        ),
    }


def _prepare_resume_context(
    form_resumes: list[ATSResumeInput],
    user,
    db: Session,
) -> tuple[list[dict], list[str]]:
    resumes = []
    empty_resume_names = []

    for resume in form_resumes:
        content = _clean_text(resume.content)
        if resume.id:
            file = Files.get_file_by_id(resume.id, db=db)
            if file and (file.user_id == user.id or user.role == 'admin'):
                content = _clean_text((file.data or {}).get('content')) or content

        if not content:
            empty_resume_names.append(resume.name)

        resumes.append(
            {
                'id': resume.id,
                'name': resume.name,
                'text_extracted': bool(content),
                'content': content or 'NO_EXTRACTED_TEXT_AVAILABLE',
            }
        )

    return resumes, empty_resume_names


def _save_ats_run_or_none(
    app_id: str,
    user_id: str,
    model_id: str,
    job_description: str,
    resumes: list[dict],
    result: dict,
    db: Session,
) -> Optional[AppRunModel]:
    try:
        return Apps.insert_new_app_run(
            app_id=app_id,
            user_id=user_id,
            model_id=model_id,
            job_description=job_description,
            resumes=[{k: v for k, v in resume.items() if k != 'content'} for resume in resumes],
            result=result,
            db=db,
        )
    except Exception as e:
        log.warning(f'ATS analysis generated but run history was not saved for app {app_id}: {e}')
        return None


@router.get('/', response_model=list[AppModel])
async def get_apps(user=Depends(get_verified_user), db: Session = Depends(get_session)):
    Apps.ensure_default_app(user.id, db=db)
    return Apps.get_apps(include_inactive=user.role == 'admin', db=db)


@router.get('/{app_id}', response_model=Optional[AppModel])
async def get_app_by_id(app_id: str, user=Depends(get_verified_user), db: Session = Depends(get_session)):
    return _get_app_for_user(app_id, user, db)


@router.post('/create', response_model=Optional[AppModel])
async def create_app(form_data: AppForm, user=Depends(get_admin_user), db: Session = Depends(get_session)):
    try:
        return Apps.insert_new_app(user.id, form_data, db=db)
    except Exception as e:
        log.exception(e)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=ERROR_MESSAGES.DEFAULT())


@router.post('/{app_id}/update', response_model=Optional[AppModel])
async def update_app_by_id(
    app_id: str,
    form_data: AppUpdateForm,
    user=Depends(get_admin_user),
    db: Session = Depends(get_session),
):
    app = Apps.update_app_by_id(app_id, form_data, db=db)
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)
    return app


@router.delete('/{app_id}/delete', response_model=bool)
async def delete_app_by_id(app_id: str, user=Depends(get_admin_user), db: Session = Depends(get_session)):
    if app_id == 'ats-screener':
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Default ATS app cannot be deleted.')

    deleted = Apps.delete_app_by_id(app_id, db=db)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)
    return True


@router.get('/{app_id}/ats/runs', response_model=list[AppRunModel])
async def get_ats_runs(app_id: str, user=Depends(get_verified_user), db: Session = Depends(get_session)):
    _get_app_for_user(app_id, user, db)
    user_id = None if user.role == 'admin' else user.id
    try:
        return [
            run.model_copy(update={'result': _sanitize_ats_result(run.result)})
            for run in Apps.get_app_runs(app_id, user_id=user_id, db=db)
        ]
    except Exception as e:
        log.warning(f'Unable to load ATS run history for app {app_id}: {e}')
        return []


@router.delete('/{app_id}/ats/runs', response_model=dict)
async def delete_ats_runs(app_id: str, user=Depends(get_verified_user), db: Session = Depends(get_session)):
    _get_app_for_user(app_id, user, db)
    user_id = None if user.role == 'admin' else user.id
    try:
        deleted = Apps.delete_app_runs(app_id, user_id=user_id, db=db)
    except Exception as e:
        log.warning(f'Unable to clear ATS run history for app {app_id}: {e}')
        deleted = 0
    return {'deleted': deleted}


@router.delete('/{app_id}/ats/runs/{run_id}', response_model=bool)
async def delete_ats_run_by_id(
    app_id: str,
    run_id: str,
    user=Depends(get_verified_user),
    db: Session = Depends(get_session),
):
    _get_app_for_user(app_id, user, db)
    user_id = None if user.role == 'admin' else user.id
    try:
        deleted = Apps.delete_app_run_by_id(run_id, user_id=user_id, db=db)
    except Exception as e:
        log.warning(f'Unable to delete ATS run {run_id} for app {app_id}: {e}')
        deleted = False
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)
    return True


@router.post('/{app_id}/ats/analyze')
@router.post('/{app_id}/ats/analyze/', include_in_schema=False)
async def analyze_ats_app(
    request: Request,
    app_id: str,
    form_data: ATSAnalysisForm,
    user=Depends(get_verified_user),
    db: Session = Depends(get_session),
):
    app = _get_app_for_user(app_id, user, db)

    if not form_data.job_description.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Job description is required.')
    if not form_data.resumes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Upload at least one resume.')

    resumes, empty_resume_names = _prepare_resume_context(form_data.resumes, user, db)
    if empty_resume_names and len(empty_resume_names) == len(resumes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='No readable resume text was extracted. Upload a text-based PDF/DOCX or paste resume text before analysing.',
        )

    model_id = form_data.model_id or app.model_id
    prompt = {
        'job_description': _clean_text(form_data.job_description),
        'resumes': [
            {
                'resume_id': resume.get('id'),
                'file_name': resume.get('name'),
                'text_extracted': resume.get('text_extracted'),
                'resume_text': resume.get('content'),
            }
            for resume in resumes
        ],
        'instructions': (
            'Analyse only the uploaded resumes listed in resumes. Do not invent, add, or rename candidates. '
            'Return exactly one candidate object for each uploaded resume, in ranked order. '
            'Use the candidate name from the resume text when it is clearly present; otherwise use file_name. '
            'If text_extracted is false or resume_text is NO_EXTRACTED_TEXT_AVAILABLE, say that extraction failed '
            'and score that resume low instead of guessing. Give response in JSON only. '
            'Return strictly JSON with keys: candidates, summary. '
            'Each candidate must have rank, name, role, score, strengths, gaps, action. '
            'score must be 0-100. strengths, gaps, and action must be concise strings, not arrays.'
        ),
    }
    if empty_resume_names:
        prompt['extraction_warning'] = (
            'No readable text was extracted for these files: ' + ', '.join(empty_resume_names)
        )

    try:
        response = await generate_chat_completion(
            request,
            form_data={
                'model': model_id,
                'messages': [
                    {'role': 'system', 'content': app.system_prompt},
                    {'role': 'user', 'content': json.dumps(prompt)},
                ],
                'stream': False,
                'metadata': {'task': 'ats_analysis', 'app_id': app_id},
            },
            user=user,
        )
        parsed = _parse_json_response(_extract_completion_content(response))
        if parsed and isinstance(parsed.get('candidates'), list):
            parsed = _normalize_ats_result(parsed)
            run = _save_ats_run_or_none(app_id, user.id, model_id, form_data.job_description, resumes, parsed, db)
            return {
                **parsed,
                **({'run_id': run.id, 'created_at': run.created_at} if run else {}),
            }
    except Exception as e:
        log.exception(f'ATS model analysis failed for app {app_id}')
        if not form_data.allow_fallback:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f'Model analysis failed for {model_id}: {str(e)}',
            )

    if not form_data.allow_fallback:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f'Model {model_id} did not return valid ATS JSON.',
        )

    result = _fallback_analysis(form_data.job_description, resumes)
    run = _save_ats_run_or_none(app_id, user.id, model_id, form_data.job_description, resumes, result, db)
    return {
        **result,
        **({'run_id': run.id, 'created_at': run.created_at} if run else {}),
    }
