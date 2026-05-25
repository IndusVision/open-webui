import { WEBUI_API_BASE_URL } from '$lib/constants';
import type { IndusApp } from '$lib/components/apps/appsStore';

type ApiApp = {
	id: string;
	user_id?: string;
	name: string;
	description: string;
	category: string;
	model_id: string;
	system_prompt: string;
	tags?: string[];
	status?: string;
	uses?: string;
	is_active?: boolean;
	created_at?: number;
	updated_at?: number;
};

export type AtsResumeInput = {
	id?: string;
	name: string;
	content?: string;
};

export type AtsCandidateResult = {
	rank: number;
	name: string;
	role: string;
	score: number;
	strengths: string;
	gaps: string;
	action: string;
};

export type AtsAnalysisResult = {
	run_id?: string;
	created_at?: number;
	candidates: AtsCandidateResult[];
	summary: string;
};

export type AtsAnalysisRun = {
	id: string;
	app_id: string;
	user_id: string;
	model_id: string;
	job_description: string;
	resumes: AtsResumeInput[];
	result: AtsAnalysisResult;
	created_at: number;
};

const sanitizeAtsAnalysisResult = (result: Partial<AtsAnalysisResult> | null): AtsAnalysisResult => ({
	run_id: result?.run_id,
	created_at: result?.created_at,
	candidates: Array.isArray(result?.candidates) ? result.candidates : [],
	summary: result?.summary ?? ''
});

const headers = (token: string) => ({
	Accept: 'application/json',
	'Content-Type': 'application/json',
	authorization: `Bearer ${token}`
});

const handleResponse = async (res: Response) => {
	if (!res.ok) {
		const error = await res.json().catch(() => null);
		throw error?.detail ?? error?.message ?? `Request failed with status ${res.status}`;
	}

	return res.json();
};

export const mapAppFromApi = (app: ApiApp): IndusApp => ({
	id: app.id,
	name: app.name,
	description: app.description,
	category: app.category,
	modelId: app.model_id,
	systemPrompt: app.system_prompt,
	tags: app.tags ?? [],
	status: app.status === 'Draft' ? 'Draft' : 'Live',
	uses: app.uses ?? '0 uses',
	isActive: app.is_active ?? true,
	createdAt: app.created_at,
	updatedAt: app.updated_at ?? Date.now()
});

const mapAppToApi = (app: IndusApp) => ({
	id: app.id,
	name: app.name,
	description: app.description,
	category: app.category,
	model_id: app.modelId,
	system_prompt: app.systemPrompt,
	tags: app.tags,
	status: app.status,
	uses: app.uses,
	is_active: app.isActive ?? true
});

const mapAppUpdateToApi = (app: Partial<IndusApp>) => ({
	...(app.name !== undefined ? { name: app.name } : {}),
	...(app.description !== undefined ? { description: app.description } : {}),
	...(app.category !== undefined ? { category: app.category } : {}),
	...(app.modelId !== undefined ? { model_id: app.modelId } : {}),
	...(app.systemPrompt !== undefined ? { system_prompt: app.systemPrompt } : {}),
	...(app.tags !== undefined ? { tags: app.tags } : {}),
	...(app.status !== undefined ? { status: app.status } : {}),
	...(app.uses !== undefined ? { uses: app.uses } : {}),
	...(app.isActive !== undefined ? { is_active: app.isActive } : {})
});

export const getApps = async (token: string): Promise<IndusApp[]> => {
	const apps = await fetch(`${WEBUI_API_BASE_URL}/apps/`, {
		method: 'GET',
		headers: headers(token)
	}).then(handleResponse);

	return Array.isArray(apps) ? apps.map(mapAppFromApi) : [];
};

export const getAppById = async (token: string, appId: string): Promise<IndusApp> => {
	const app = await fetch(`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}`, {
		method: 'GET',
		headers: headers(token)
	}).then(handleResponse);

	return mapAppFromApi(app);
};

export const createApp = async (token: string, app: IndusApp): Promise<IndusApp> => {
	const created = await fetch(`${WEBUI_API_BASE_URL}/apps/create`, {
		method: 'POST',
		headers: headers(token),
		body: JSON.stringify(mapAppToApi(app))
	}).then(handleResponse);

	return mapAppFromApi(created);
};

export const updateApp = async (
	token: string,
	appId: string,
	app: Partial<IndusApp>
): Promise<IndusApp> => {
	const updated = await fetch(`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}/update`, {
		method: 'POST',
		headers: headers(token),
		body: JSON.stringify(mapAppUpdateToApi(app))
	}).then(handleResponse);

	return mapAppFromApi(updated);
};

// ATS analysis now reuses the same /api/chat/completions flow as chat uploads.
// Keep this retired endpoint client commented so the custom ATS API/payload is not called.
// export const analyzeAtsApp = async (
// 	token: string,
// 	appId: string,
// 	payload: {
// 		jobDescription: string;
// 		modelId?: string;
// 		resumes: AtsResumeInput[];
// 		allowFallback?: boolean;
// 	}
// ): Promise<AtsAnalysisResult> => {
// 	const result = await fetch(`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}/ats/analyze`, {
// 		method: 'POST',
// 		headers: headers(token),
// 		body: JSON.stringify({
// 			job_description: payload.jobDescription,
// 			model_id: payload.modelId,
// 			resumes: payload.resumes,
// 			allow_fallback: payload.allowFallback ?? false
// 		})
// 	}).then(handleResponse);
//
// 	return sanitizeAtsAnalysisResult(result);
// };

export const getAtsRuns = async (token: string, appId: string): Promise<AtsAnalysisRun[]> => {
	const runs = await fetch(`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}/ats/runs`, {
		method: 'GET',
		headers: headers(token)
	}).then(handleResponse);

	return Array.isArray(runs)
		? runs.map((run) => ({
				...run,
				result: sanitizeAtsAnalysisResult(run.result)
			}))
		: [];
};

export const deleteAtsRun = async (token: string, appId: string, runId: string): Promise<boolean> => {
	const deleted = await fetch(
		`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}/ats/runs/${encodeURIComponent(runId)}`,
		{
			method: 'DELETE',
			headers: headers(token)
		}
	).then(handleResponse);

	return Boolean(deleted);
};

export const clearAtsRuns = async (
	token: string,
	appId: string
): Promise<{ deleted: number }> => {
	return fetch(`${WEBUI_API_BASE_URL}/apps/${encodeURIComponent(appId)}/ats/runs`, {
		method: 'DELETE',
		headers: headers(token)
	}).then(handleResponse);
};
