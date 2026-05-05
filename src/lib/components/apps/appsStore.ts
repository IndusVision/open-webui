export type IndusApp = {
	id: string;
	name: string;
	description: string;
	category: string;
	modelId: string;
	systemPrompt: string;
	tags: string[];
	status: 'Live' | 'Draft';
	uses: string;
	isActive?: boolean;
	createdAt?: number;
	updatedAt: number;
};

export const APPS_STORAGE_KEY = 'indusvision-app-hub-apps';

export const defaultAtsApp: IndusApp = {
	id: 'ats-screener',
	name: 'ATS Screener',
	description: 'Screen and rank applicants against job descriptions automatically.',
	category: 'HR & Recruiting',
	modelId: 'qwen3.5:27B',
	systemPrompt:
		'You are an expert ATS assistant. When given a job description and candidate resumes, score each match from 0-100 and summarize strengths, gaps, and next actions.',
	tags: ['HR', 'Hiring'],
	status: 'Live',
	uses: '1.2k uses',
	updatedAt: Date.now()
};

export const ensureDefaultApps = (apps: IndusApp[]) => {
	const hasAts = apps.some((app) => app.id === defaultAtsApp.id);
	return hasAts ? apps : [defaultAtsApp, ...apps];
};

export const loadApps = (): IndusApp[] => {
	if (typeof localStorage === 'undefined') {
		return [defaultAtsApp];
	}

	try {
		const stored = JSON.parse(localStorage.getItem(APPS_STORAGE_KEY) ?? '[]');
		return ensureDefaultApps(Array.isArray(stored) ? stored : []);
	} catch {
		return [defaultAtsApp];
	}
};

export const saveApps = (apps: IndusApp[]) => {
	if (typeof localStorage === 'undefined') {
		return;
	}

	localStorage.setItem(APPS_STORAGE_KEY, JSON.stringify(apps));
};
