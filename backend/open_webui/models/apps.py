import time
import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import BigInteger, Boolean, Column, JSON, String, Text
from sqlalchemy.orm import Session

from open_webui.internal.db import Base, get_db_context


####################
# App DB Schema
####################


class App(Base):
    __tablename__ = 'indus_app'

    id = Column(String, primary_key=True, unique=True)
    user_id = Column(String)
    name = Column(Text)
    description = Column(Text)
    category = Column(Text)
    model_id = Column(Text)
    system_prompt = Column(Text)
    tags = Column(JSON, nullable=True)
    status = Column(Text, default='Live')
    uses = Column(Text, default='0 uses')
    is_active = Column(Boolean, default=True)
    created_at = Column(BigInteger)
    updated_at = Column(BigInteger)


class AppRun(Base):
    __tablename__ = 'indus_app_run'

    id = Column(String, primary_key=True, unique=True)
    app_id = Column(String)
    user_id = Column(String)
    model_id = Column(Text)
    job_description = Column(Text)
    resumes = Column(JSON, nullable=True)
    result = Column(JSON, nullable=True)
    created_at = Column(BigInteger)


class AppModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    description: str
    category: str
    model_id: str
    system_prompt: str
    tags: list[str] = Field(default_factory=list)
    status: str = 'Live'
    uses: str = '0 uses'
    is_active: bool = True
    created_at: int
    updated_at: int


class AppRunModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    app_id: str
    user_id: str
    model_id: str
    job_description: str
    resumes: list[dict] = Field(default_factory=list)
    result: dict = Field(default_factory=dict)
    created_at: int


class AppForm(BaseModel):
    id: Optional[str] = None
    name: str
    description: str
    category: str = 'HR & Recruiting'
    model_id: str
    system_prompt: str
    tags: list[str] = Field(default_factory=list)
    status: str = 'Live'
    uses: str = '0 uses'
    is_active: bool = True


class AppUpdateForm(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    model_id: Optional[str] = None
    system_prompt: Optional[str] = None
    tags: Optional[list[str]] = None
    status: Optional[str] = None
    uses: Optional[str] = None
    is_active: Optional[bool] = None


class AppsTable:
    def insert_new_app(self, user_id: str, form_data: AppForm, db: Optional[Session] = None) -> Optional[AppModel]:
        with get_db_context(db) as db:
            now = int(time.time())
            app = App(
                **{
                    **form_data.model_dump(),
                    'id': form_data.id or str(uuid.uuid4()),
                    'user_id': user_id,
                    'created_at': now,
                    'updated_at': now,
                }
            )
            db.add(app)
            db.commit()
            db.refresh(app)
            return AppModel.model_validate(app)

    def ensure_default_app(self, user_id: str, db: Optional[Session] = None) -> Optional[AppModel]:
        with get_db_context(db) as db:
            existing = db.get(App, 'ats-screener')
            if existing:
                return AppModel.model_validate(existing)

            default_app = AppForm(
                id='ats-screener',
                name='ATS Screener',
                description='Screen and rank applicants against job descriptions automatically.',
                category='HR & Recruiting',
                model_id='qwen3.5:27B',
                system_prompt=(
                    'You are an expert ATS assistant. When given a job description and candidate resumes, '
                    'score each match from 0-100 and summarize strengths, gaps, and next actions.'
                ),
                tags=['HR', 'Hiring'],
                status='Live',
                uses='1.2k uses',
                is_active=True,
            )
            return self.insert_new_app(user_id, default_app, db=db)

    def get_apps(self, include_inactive: bool = False, db: Optional[Session] = None) -> list[AppModel]:
        with get_db_context(db) as db:
            query = db.query(App)
            if not include_inactive:
                query = query.filter(App.is_active == True)  # noqa: E712
            return [AppModel.model_validate(app) for app in query.order_by(App.updated_at.desc()).all()]

    def get_app_by_id(self, app_id: str, db: Optional[Session] = None) -> Optional[AppModel]:
        with get_db_context(db) as db:
            app = db.get(App, app_id)
            return AppModel.model_validate(app) if app else None

    def update_app_by_id(
        self,
        app_id: str,
        form_data: AppUpdateForm,
        db: Optional[Session] = None,
    ) -> Optional[AppModel]:
        with get_db_context(db) as db:
            app = db.get(App, app_id)
            if not app:
                return None

            data = form_data.model_dump(exclude_unset=True)
            for key, value in data.items():
                setattr(app, key, value)

            app.updated_at = int(time.time())
            db.commit()
            db.refresh(app)
            return AppModel.model_validate(app)

    def delete_app_by_id(self, app_id: str, db: Optional[Session] = None) -> bool:
        with get_db_context(db) as db:
            app = db.get(App, app_id)
            if not app:
                return False

            db.delete(app)
            db.commit()
            return True

    def insert_new_app_run(
        self,
        app_id: str,
        user_id: str,
        model_id: str,
        job_description: str,
        resumes: list[dict],
        result: dict,
        db: Optional[Session] = None,
    ) -> Optional[AppRunModel]:
        with get_db_context(db) as db:
            run = AppRun(
                id=str(uuid.uuid4()),
                app_id=app_id,
                user_id=user_id,
                model_id=model_id,
                job_description=job_description,
                resumes=resumes,
                result=result,
                created_at=int(time.time()),
            )
            db.add(run)
            db.commit()
            db.refresh(run)
            return AppRunModel.model_validate(run)

    def get_app_runs(
        self,
        app_id: str,
        user_id: Optional[str] = None,
        limit: int = 10,
        db: Optional[Session] = None,
    ) -> list[AppRunModel]:
        with get_db_context(db) as db:
            query = db.query(AppRun).filter(AppRun.app_id == app_id)
            if user_id:
                query = query.filter(AppRun.user_id == user_id)
            return [
                AppRunModel.model_validate(run)
                for run in query.order_by(AppRun.created_at.desc()).limit(limit).all()
            ]

    def delete_app_run_by_id(
        self,
        run_id: str,
        user_id: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> bool:
        with get_db_context(db) as db:
            query = db.query(AppRun).filter(AppRun.id == run_id)
            if user_id:
                query = query.filter(AppRun.user_id == user_id)

            run = query.first()
            if not run:
                return False

            db.delete(run)
            db.commit()
            return True

    def delete_app_runs(
        self,
        app_id: str,
        user_id: Optional[str] = None,
        db: Optional[Session] = None,
    ) -> int:
        with get_db_context(db) as db:
            query = db.query(AppRun).filter(AppRun.app_id == app_id)
            if user_id:
                query = query.filter(AppRun.user_id == user_id)

            count = query.count()
            query.delete(synchronize_session=False)
            db.commit()
            return count


Apps = AppsTable()
