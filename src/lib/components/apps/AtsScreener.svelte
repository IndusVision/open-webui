<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import {
		analyzeAtsApp,
		clearAtsRuns,
		deleteAtsRun,
		getAtsRuns,
		getAppById as getAppByIdRequest,
		updateApp as updateAppRequest,
		type AtsAnalysisResult,
		type AtsAnalysisRun,
		type AtsCandidateResult
	} from '$lib/apis/apps';
	import { getFileById, uploadFile } from '$lib/apis/files';
	import { models, user } from '$lib/stores';
	import { onMount } from 'svelte';
	import ArrowLeft from '$lib/components/icons/ArrowLeft.svelte';
	import DocumentArrowUp from '$lib/components/icons/DocumentArrowUp.svelte';
	import { defaultAtsApp, loadApps, saveApps, type IndusApp } from './appsStore';

	type CandidateRow = AtsCandidateResult & {
		initials: string;
		tone: 'green' | 'amber' | 'violet';
	};

	type ResumeItem = {
		id?: string;
		name: string;
		score?: number;
		tone: 'green' | 'amber' | 'violet';
		content?: string;
	};

	let app: IndusApp = { ...defaultAtsApp };
	let selectedModel = defaultAtsApp.modelId;
	let jdFileInput: HTMLInputElement;
	let resumeFileInput: HTMLInputElement;
	let isUploadingJd = false;
	let isUploadingResume = false;
	let isAnalysing = false;
	let atsError = '';
	let jdFileName = '';
	let analysisRuns: AtsAnalysisRun[] = [];
	let selectedRunId = '';
	let jobDescription = '';

	let candidates: CandidateRow[] = [];

	let resumes: ResumeItem[] = [];
	let analysisSummary = 'Upload resumes and run analysis to generate a summary.';
	let analysisQuestion = 'What should I review first?';
	let analysisAnswer = 'Upload a job description and resumes, then run analysis.';

	$: availableModels = ($models ?? []).map((model) => ({
		value: model.id,
		label: model.name || model.id
	}));
	$: modelLabel =
		availableModels.find((model) => model.value === selectedModel)?.label || selectedModel || app.modelId;
	$: candidateCount = candidates.length || resumes.length;
	$: savedAtLabel = selectedRunId
		? new Date((analysisRuns.find((run) => run.id === selectedRunId)?.created_at ?? 0) * 1000).toLocaleString()
		: '';

	const getToken = () => (typeof localStorage === 'undefined' ? '' : (localStorage.token ?? ''));

	const loadApp = async () => {
		const appId = $page.url.searchParams.get('app') ?? defaultAtsApp.id;

		try {
			app = await getAppByIdRequest(getToken(), appId);
			const apps = loadApps();
			saveApps([app, ...apps.filter((item) => item.id !== app.id)]);
		} catch (error) {
			console.error(error);
			app = loadApps().find((item) => item.id === appId) ?? defaultAtsApp;
		}

		selectedModel = app.modelId;
	};

	const applyAnalysisResult = (result: AtsAnalysisResult, runResumes = resumes) => {
		candidates = result.candidates.map((candidate) => ({
			...candidate,
			initials: initialsForName(candidate.name),
			tone: toneForScore(candidate.score)
		}));

		resumes = runResumes.map((resume) => {
			const candidate = result.candidates.find((item) =>
				resume.name.toLowerCase().includes(item.name.toLowerCase().split(' ')[0] ?? '')
			);
			return {
				...resume,
				score: candidate?.score ?? resume.score,
				tone: toneForScore(candidate?.score ?? resume.score ?? 0)
			};
		});
		analysisSummary = result.summary;
		analysisQuestion = result.question;
		analysisAnswer = result.answer;
	};

	const loadAnalysisRuns = async (restoreLatest = false) => {
		try {
			analysisRuns = await getAtsRuns(getToken(), app.id);
			if (restoreLatest && analysisRuns.length > 0) {
				selectRun(analysisRuns[0]);
			}
		} catch (error) {
			console.error(error);
		}
	};

	onMount(async () => {
		await loadApp();
		await loadAnalysisRuns(true);
	});

	const saveModel = async () => {
		app = { ...app, modelId: selectedModel, updatedAt: Date.now() };

		if ($user?.role === 'admin') {
			try {
				app = await updateAppRequest(getToken(), app.id, app);
			} catch (error) {
				console.error(error);
			}
		}

		const apps = loadApps();
		saveApps([app, ...apps.filter((item) => item.id !== app.id)]);
	};

	const readFallbackText = async (file: File) => {
		try {
			return await file.text();
		} catch {
			return '';
		}
	};

	const uploadAndExtractFile = async (file: File, kind: 'job-description' | 'resume') => {
		try {
			const uploaded = await uploadFile(getToken(), file, { app_id: app.id, kind }, true);
			const stored = await getFileById(getToken(), uploaded.id);
			return {
				id: uploaded.id,
				name: file.name,
				content: stored?.data?.content ?? uploaded?.data?.content ?? ''
			};
		} catch (error) {
			console.error(error);
			return {
				name: file.name,
				content: await readFallbackText(file)
			};
		}
	};

	const uploadJobDescription = async () => {
		const file = jdFileInput?.files?.[0];
		if (!file) {
			return;
		}

		isUploadingJd = true;
		atsError = '';
		const uploaded = await uploadAndExtractFile(file, 'job-description');
		jdFileName = uploaded.name;
		if (uploaded.content?.trim()) {
			jobDescription = uploaded.content;
		} else {
			atsError = 'JD uploaded, but no text was extracted. You can paste the JD into the box.';
		}
		isUploadingJd = false;
		jdFileInput.value = '';
	};

	const uploadResumes = async () => {
		const files = Array.from(resumeFileInput?.files ?? []);
		if (files.length === 0) {
			return;
		}

		isUploadingResume = true;
		atsError = '';
		const uploadedResumes: ResumeItem[] = [];
		for (const file of files) {
			const uploaded = await uploadAndExtractFile(file, 'resume');
			uploadedResumes.push({
				...uploaded,
				tone: 'violet'
			});
		}

		resumes = uploadedResumes;
		candidates = [];
		analysisSummary = 'Resumes uploaded. Run analysis to rank candidates against the job description.';
		analysisQuestion = 'What should I review first?';
		analysisAnswer = 'Start by running the ATS analysis after confirming the job description text.';
		isUploadingResume = false;
		resumeFileInput.value = '';
	};

	const toneForScore = (score: number): CandidateRow['tone'] => {
		if (score >= 80) {
			return 'green';
		}
		if (score >= 68) {
			return 'amber';
		}
		return 'violet';
	};

	const initialsForName = (name: string) =>
		name
			.split(/\s+/)
			.filter(Boolean)
			.slice(0, 2)
			.map((part) => part[0])
			.join('')
			.toUpperCase() || 'CA';

	const selectRun = (run: AtsAnalysisRun) => {
		selectedRunId = run.id;
		selectedModel = run.model_id;
		jobDescription = run.job_description;
		const runResumes = run.resumes.map((resume) => ({
			id: resume.id,
			name: resume.name,
			content: resume.content,
			tone: 'violet' as const
		}));
		applyAnalysisResult(run.result, runResumes);
	};

	const runAnalysis = async () => {
		if (!jobDescription.trim()) {
			atsError = 'Paste or upload a job description before running analysis.';
			return;
		}
		if (resumes.length === 0) {
			atsError = 'Upload at least one resume before running analysis.';
			return;
		}

		isAnalysing = true;
		atsError = '';

		try {
			const result = await analyzeAtsApp(getToken(), app.id, {
				jobDescription,
				modelId: selectedModel,
				resumes: resumes.map((resume) => ({
					id: resume.id,
					name: resume.name,
					content: resume.content
				})),
				allowFallback: false
			});

			applyAnalysisResult(result);
			selectedRunId = result.run_id ?? '';
			await loadAnalysisRuns();
		} catch (error) {
			console.error(error);
			if (typeof error === 'string' && error.includes('Method Not Allowed')) {
				atsError = 'The backend Apps API is still returning Method Not Allowed. Restart the backend so the ATS analysis endpoint is active, then try again.';
			} else {
				atsError = typeof error === 'string' ? error : 'Model analysis did not run. Please check the selected model and backend logs.';
			}
		} finally {
			isAnalysing = false;
		}
	};

	const deleteRun = async (run: AtsAnalysisRun) => {
		try {
			await deleteAtsRun(getToken(), app.id, run.id);
			analysisRuns = analysisRuns.filter((item) => item.id !== run.id);
			if (selectedRunId === run.id) {
				selectedRunId = '';
			}
		} catch (error) {
			console.error(error);
			atsError = typeof error === 'string' ? error : 'Unable to delete analysis run.';
		}
	};

	const clearRuns = async () => {
		try {
			await clearAtsRuns(getToken(), app.id);
			analysisRuns = [];
			selectedRunId = '';
		} catch (error) {
			console.error(error);
			atsError = typeof error === 'string' ? error : 'Unable to clear analysis runs.';
		}
	};

	const downloadTextFile = (filename: string, content: string, type: string) => {
		const blob = new Blob([content], { type });
		const url = URL.createObjectURL(blob);
		const link = document.createElement('a');
		link.href = url;
		link.download = filename;
		link.click();
		URL.revokeObjectURL(url);
	};

	const exportCsv = () => {
		const rows = [
			['Rank', 'Candidate', 'Score', 'Strengths', 'Gaps', 'Action'],
			...candidates.map((candidate) => [
				candidate.rank,
				candidate.name,
				candidate.score,
				candidate.strengths,
				candidate.gaps,
				candidate.action
			])
		];
		const csv = rows
			.map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(','))
			.join('\n');
		downloadTextFile('ats-analysis.csv', csv, 'text/csv;charset=utf-8');
	};

	const exportPdf = () => {
		const report = `
			<html>
				<head>
					<title>ATS Analysis</title>
					<style>
						body { font-family: Arial, sans-serif; padding: 28px; color: #111; }
						h1 { margin-bottom: 4px; }
						table { width: 100%; border-collapse: collapse; margin-top: 18px; }
						th, td { border: 1px solid #ddd; padding: 8px; text-align: left; font-size: 12px; }
						th { background: #f4f4f4; }
						.summary { margin-top: 18px; padding: 12px; background: #eef6ff; }
					</style>
				</head>
				<body>
					<h1>${app.name}</h1>
					<p>Model: ${modelLabel}</p>
					<table>
						<thead><tr><th>Rank</th><th>Candidate</th><th>Score</th><th>Strengths</th><th>Gaps</th><th>Action</th></tr></thead>
						<tbody>
							${candidates
								.map(
									(candidate) =>
										`<tr><td>${candidate.rank}</td><td>${candidate.name}</td><td>${candidate.score}/100</td><td>${candidate.strengths}</td><td>${candidate.gaps}</td><td>${candidate.action}</td></tr>`
								)
								.join('')}
						</tbody>
					</table>
					<div class="summary"><strong>Analysis summary</strong><p>${analysisSummary}</p></div>
				</body>
			</html>`;
		const printWindow = window.open('', '_blank');
		if (!printWindow) {
			downloadTextFile('ats-analysis.html', report, 'text/html;charset=utf-8');
			return;
		}
		printWindow.document.write(report);
		printWindow.document.close();
		printWindow.print();
	};
</script>

<svelte:head>
	<title>{app.name}</title>
</svelte:head>

<div class="iv-ats-page">
	<header class="iv-ats-header">
		<div class="iv-title-group">
			<button class="iv-icon-button" on:click={() => goto('/apps')} aria-label="Back to apps">
				<ArrowLeft className="size-4" />
			</button>
			<div class="iv-app-mark">ATS</div>
			<div>
				<h1>{app.name}</h1>
				<p>Analysing {candidateCount} candidate{candidateCount === 1 ? '' : 's'} - {modelLabel}</p>
			</div>
			<span class="iv-live">Active</span>
		</div>
		<button class="iv-share-button">Share app</button>
	</header>

	<div class="iv-ats-grid">
		<aside class="iv-input-panel">
			<section>
				<h2>Job description</h2>
				<p>{jdFileName ? jdFileName : 'Paste or upload a JD to begin'}</p>
				<textarea bind:value={jobDescription}></textarea>
				<input
					class="sr-only"
					type="file"
					accept=".pdf,.doc,.docx,.txt,.md"
					bind:this={jdFileInput}
					on:change={uploadJobDescription}
				/>
				<button class="iv-upload-button" on:click={() => jdFileInput?.click()} disabled={isUploadingJd}>
					<DocumentArrowUp className="size-4" />
					{isUploadingJd ? 'Uploading JD...' : 'Upload JD (.pdf / .docx)'}
				</button>
			</section>

			<section>
				<div class="iv-section-row">
					<h2>Resumes</h2>
					<span>{resumes.length} uploaded</span>
				</div>
				<div class="iv-resume-list">
					{#each resumes as resume}
						<div class="iv-resume-item">
							<span class="doc">Doc</span>
							<strong>{resume.name}</strong>
							<small class={resume.tone}>{resume.score ? `${resume.score}%` : 'Ready'}</small>
						</div>
					{/each}
				</div>
				<input
					class="sr-only"
					type="file"
					accept=".pdf,.doc,.docx,.txt,.md"
					multiple
					bind:this={resumeFileInput}
					on:change={uploadResumes}
				/>
				<button
					class="iv-upload-button muted"
					on:click={() => resumeFileInput?.click()}
					disabled={isUploadingResume}
				>
					{isUploadingResume ? 'Uploading resumes...' : '+ Add resumes'}
				</button>
			</section>
		</aside>

		<main class="iv-results-panel">
			<div class="iv-results-banner">
				<div class="iv-app-mark">ATS</div>
				<div>
					<h2>{app.name}</h2>
					<p>Ranked by overall fit score</p>
				</div>
				<button on:click={runAnalysis} disabled={isAnalysing}>
					{isAnalysing ? 'Analysing...' : 'Re-analyse'}
				</button>
			</div>

			{#if atsError}
				<div class="iv-error-banner">{atsError}</div>
			{/if}

			<section class="iv-results-card">
				<div class="iv-section-row">
					<h2>Screening results</h2>
					<span>Ranked by overall fit score</span>
				</div>

				<div class="iv-table">
					<div class="iv-table-head">
						<span>Candidate</span>
						<span>Score</span>
						<span>Key strengths</span>
						<span>Gaps</span>
						<span>Action</span>
					</div>

					{#each candidates as candidate}
						<div class="iv-table-row">
							<div class="candidate">
								<span class="rank">{candidate.rank}</span>
								<span class="avatar {candidate.tone}">{candidate.initials}</span>
								<div>
									<strong>{candidate.name}</strong>
									<small>{candidate.role}</small>
								</div>
							</div>
							<span class="score {candidate.tone}">{candidate.score}/100</span>
							<span>{candidate.strengths}</span>
							<span>{candidate.gaps}</span>
							<button class:primary={candidate.rank === 1}>{candidate.action}</button>
						</div>
					{/each}
					{#if candidates.length === 0}
						<div class="iv-empty-results">Upload resumes and run analysis to generate ranked results.</div>
					{/if}
				</div>
			</section>

			<section class="iv-summary-card">
				<strong>Analysis summary</strong>
				<p>{analysisSummary}</p>
			</section>

			<section class="iv-chat-history">
				<h2>Chat history</h2>
				<div>{analysisQuestion}</div>
				<p>{analysisAnswer}</p>
			</section>
		</main>

		<aside class="iv-settings-panel">
			<h2>Settings</h2>
			<label>
				<span>Model</span>
				<select bind:value={selectedModel} on:change={saveModel}>
					{#if availableModels.length === 0}
						<option value={selectedModel}>{selectedModel}</option>
					{:else}
						{#each availableModels as model}
							<option value={model.value}>{model.label}</option>
						{/each}
					{/if}
				</select>
			</label>

			<div class="iv-run-history">
				<h3>Recent analyses</h3>
				{#if analysisRuns.length === 0}
					<p>No saved runs yet</p>
				{:else}
					{#each analysisRuns as run}
						<div class="iv-run-item" class:active={selectedRunId === run.id}>
							<button on:click={() => selectRun(run)}>
								<span>{new Date(run.created_at * 1000).toLocaleDateString()}</span>
								<strong>{run.result?.candidates?.[0]?.name ?? 'Analysis run'}</strong>
							</button>
							<button class="delete" aria-label="Delete analysis run" on:click={() => deleteRun(run)}>
								Delete
							</button>
						</div>
					{/each}
					<button class="iv-clear-runs" on:click={clearRuns}>Clear history</button>
				{/if}
				{#if savedAtLabel}
					<small>Loaded {savedAtLabel}</small>
				{/if}
			</div>

			<div class="iv-weights">
				<h3>Scoring weights</h3>
				<div><span>Technical fit</span><strong>100%</strong></div>
				<div><span>Experience</span><strong>80%</strong></div>
				<div><span>Domain match</span><strong>90%</strong></div>
				<div><span>Leadership</span><strong>70%</strong></div>
			</div>

			<div class="iv-output">
				<h3>Output format</h3>
				<button class="active">Ranked table</button>
				<button>Detailed report</button>
			</div>

			<div class="iv-output">
				<h3>Export</h3>
				<button on:click={exportPdf} disabled={candidates.length === 0}>Export PDF</button>
				<button on:click={exportCsv} disabled={candidates.length === 0}>Export CSV</button>
			</div>

			<div class="iv-checks">
				<h3>Applied restrictions</h3>
				<label><input type="checkbox" checked /> Model selected</label>
				<label><input type="checkbox" checked /> No export by default</label>
				<label><input type="checkbox" checked /> Rate limited</label>
			</div>
		</aside>
	</div>
</div>

<style>
	.iv-ats-page {
		width: 100%;
		height: 100%;
		overflow: auto;
		color: var(--iv-app-text);
		background: color-mix(in oklab, var(--iv-surface) 52%, transparent);
	}

	.iv-ats-header {
		position: sticky;
		top: 0;
		z-index: 5;
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0.9rem 1.2rem;
		border-bottom: 1px solid var(--iv-border);
		background: color-mix(in oklab, var(--iv-surface-2) 94%, transparent);
		backdrop-filter: blur(16px);
	}

	.iv-title-group {
		display: flex;
		align-items: center;
		gap: 0.75rem;
	}

	.iv-icon-button,
	.iv-share-button,
	.iv-results-banner button,
	.iv-table-row button,
	.iv-upload-button,
	.iv-output button {
		border: 1px solid var(--iv-border);
		border-radius: 0.72rem;
		background: color-mix(in oklab, var(--iv-surface-2) 92%, transparent);
		color: var(--iv-app-text);
		font-weight: 800;
		cursor: pointer;
	}

	.iv-icon-button {
		display: inline-flex;
		width: 2rem;
		height: 2rem;
		align-items: center;
		justify-content: center;
	}

	.iv-share-button,
	.iv-results-banner button {
		background: var(--iv-accent-gradient);
		color: white;
		padding: 0.65rem 1.1rem;
	}

	.iv-app-mark {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.25rem;
		height: 2.25rem;
		border-radius: 0.75rem;
		border: 1px solid #7bc8b5;
		background: #e5faf3;
		color: #08765a;
		font-size: 0.75rem;
		font-weight: 900;
	}

	h1,
	h2,
	h3,
	p {
		margin: 0;
	}

	h1 {
		font-size: 1.1rem;
		font-weight: 900;
	}

	h2 {
		font-size: 0.95rem;
		font-weight: 900;
	}

	h3 {
		color: var(--iv-app-text-muted);
		font-size: 0.78rem;
		font-weight: 900;
	}

	p,
	small,
	.iv-section-row span,
	.iv-title-group p {
		color: var(--iv-app-text-muted);
		font-size: 0.78rem;
	}

	.iv-live,
	.score,
	.iv-resume-item small {
		border-radius: 999px;
		padding: 0.18rem 0.52rem;
		font-size: 0.7rem;
		font-weight: 900;
	}

	.iv-live,
	.green {
		background: #d9f8e8;
		color: #047857;
	}

	.amber {
		background: #f7ead2;
		color: #9a5b08;
	}

	.violet {
		background: #e9e4ff;
		color: #5b4cc4;
	}

	.iv-ats-grid {
		display: grid;
		grid-template-columns: minmax(260px, 320px) minmax(520px, 1fr) minmax(240px, 280px);
		min-height: calc(100% - 4.1rem);
	}

	.iv-input-panel,
	.iv-results-panel,
	.iv-settings-panel {
		padding: 1rem;
	}

	.iv-input-panel,
	.iv-settings-panel {
		background: color-mix(in oklab, var(--iv-surface) 74%, transparent);
	}

	.iv-input-panel {
		border-right: 1px solid var(--iv-border);
	}

	.iv-settings-panel {
		border-left: 1px solid var(--iv-border);
	}

	.iv-input-panel section,
	.iv-results-card,
	.iv-summary-card,
	.iv-chat-history,
	.iv-settings-panel {
		display: grid;
		gap: 0.75rem;
	}

	textarea,
	select {
		width: 100%;
		border: 1px solid var(--iv-border);
		border-radius: 0.9rem;
		background: color-mix(in oklab, var(--iv-surface-2) 92%, transparent);
		color: var(--iv-app-text);
		outline: none;
	}

	textarea {
		min-height: 13rem;
		padding: 0.85rem;
		resize: vertical;
		font-size: 0.82rem;
	}

	select {
		padding: 0.75rem;
	}

	.iv-upload-button {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.4rem;
		padding: 0.75rem;
	}

	.iv-upload-button.muted {
		color: var(--iv-app-text-muted);
	}

	.iv-section-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
	}

	.iv-resume-list {
		display: grid;
		gap: 0.65rem;
	}

	.iv-resume-item {
		display: grid;
		grid-template-columns: auto 1fr auto;
		align-items: center;
		gap: 0.55rem;
		border: 1px solid var(--iv-border);
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface-2) 86%, transparent);
		padding: 0.8rem;
	}

	.doc,
	.rank,
	.avatar {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 1.8rem;
		height: 1.8rem;
		border-radius: 0.55rem;
		background: #d9f8e8;
		color: #047857;
		font-size: 0.68rem;
		font-weight: 900;
	}

	.iv-results-banner {
		display: grid;
		grid-template-columns: auto 1fr auto;
		gap: 0.85rem;
		align-items: center;
		margin-bottom: 1rem;
		border-radius: 1rem;
		background: #ddf4ec;
		padding: 1rem;
	}

	.iv-results-banner h2 {
		color: #08765a;
	}

	.iv-results-card,
	.iv-summary-card,
	.iv-chat-history {
		border: 1px solid var(--iv-border);
		border-radius: 1rem;
		background: color-mix(in oklab, var(--iv-surface-2) 90%, transparent);
		padding: 1rem;
	}

	.iv-table {
		display: grid;
		min-width: 680px;
		overflow: auto;
	}

	.iv-table-head,
	.iv-table-row {
		display: grid;
		grid-template-columns: 2fr 0.8fr 1.45fr 1.1fr 0.85fr;
		gap: 0.75rem;
		align-items: center;
		padding: 0.75rem;
	}

	.iv-table-head {
		border-radius: 0.7rem;
		background: color-mix(in oklab, var(--iv-surface) 78%, transparent);
		color: var(--iv-app-text-muted);
		font-size: 0.75rem;
		font-weight: 900;
	}

	.iv-table-row {
		border-bottom: 1px solid var(--iv-border);
	}

	.iv-empty-results,
	.iv-error-banner {
		border-radius: 0.8rem;
		padding: 0.8rem;
		color: var(--iv-app-text-muted);
		font-size: 0.84rem;
		font-weight: 800;
	}

	.iv-empty-results {
		background: color-mix(in oklab, var(--iv-surface) 82%, transparent);
	}

	.iv-error-banner {
		margin-bottom: 1rem;
		background: #fff2dc;
		color: #8a4b0f;
	}

	button:disabled {
		cursor: not-allowed;
		opacity: 0.62;
	}

	.candidate {
		display: grid;
		grid-template-columns: auto auto 1fr;
		align-items: center;
		gap: 0.55rem;
	}

	.rank {
		width: 1.45rem;
		height: 1.45rem;
		background: color-mix(in oklab, var(--iv-surface) 80%, transparent);
		color: var(--iv-app-text-muted);
	}

	.avatar {
		border-radius: 50%;
	}

	.candidate strong,
	.candidate small {
		display: block;
	}

	.iv-table-row button {
		padding: 0.48rem 0.8rem;
	}

	.iv-table-row button.primary {
		background: var(--iv-accent-gradient);
		color: white;
	}

	.iv-summary-card {
		margin-top: 1rem;
		background: #e4f1fb;
		color: #16456d;
	}

	.iv-summary-card p {
		color: #16456d;
	}

	.iv-chat-history {
		margin-top: 1rem;
	}

	.iv-chat-history div,
	.iv-chat-history p {
		width: fit-content;
		max-width: 70%;
		border-radius: 0.7rem;
		padding: 0.55rem 0.7rem;
		background: color-mix(in oklab, var(--iv-surface) 86%, transparent);
	}

	.iv-chat-history p {
		background: #e4f1fb;
		color: #16456d;
	}

	.iv-weights,
	.iv-run-history,
	.iv-output,
	.iv-checks {
		display: grid;
		gap: 0.58rem;
		padding-bottom: 0.75rem;
		border-bottom: 1px solid var(--iv-border);
	}

	.iv-run-item {
		display: grid;
		grid-template-columns: 1fr auto;
		align-items: center;
		border: 1px solid transparent;
		border-radius: 0.75rem;
		background: transparent;
	}

	.iv-run-item button {
		display: grid;
		gap: 0.15rem;
		border: 0;
		background: transparent;
		color: var(--iv-app-text);
		padding: 0.55rem 0.65rem;
		text-align: left;
	}

	.iv-run-item:hover,
	.iv-run-item.active {
		background: color-mix(in oklab, var(--iv-surface-2) 88%, transparent);
		border-color: var(--iv-border);
	}

	.iv-run-item button.delete {
		color: var(--iv-app-text-muted);
		font-size: 0.72rem;
		font-weight: 900;
	}

	.iv-clear-runs {
		border: 1px solid var(--iv-border);
		border-radius: 0.7rem;
		background: transparent;
		color: var(--iv-app-text-muted);
		padding: 0.5rem 0.65rem;
		text-align: center;
	}

	.iv-run-history span,
	.iv-run-history p,
	.iv-run-history small {
		color: var(--iv-app-text-muted);
		font-size: 0.74rem;
	}

	.iv-weights div {
		display: flex;
		justify-content: space-between;
		color: var(--iv-app-text-muted);
		font-size: 0.82rem;
	}

	.iv-weights strong {
		border-radius: 0.45rem;
		background: #ddecfb;
		color: #2167a7;
		padding: 0.08rem 0.42rem;
	}

	.iv-output button {
		padding: 0.62rem 0.75rem;
		text-align: left;
		color: var(--iv-app-text-muted);
	}

	.iv-output button.active {
		background: #ddecfb;
		color: #2167a7;
	}

	.iv-checks label {
		display: flex;
		align-items: center;
		gap: 0.45rem;
		color: var(--iv-app-text-muted);
		font-size: 0.82rem;
	}

	@media (max-width: 1180px) {
		.iv-ats-grid {
			grid-template-columns: 1fr;
		}

		.iv-input-panel,
		.iv-settings-panel {
			border: 0;
		}

		.iv-table {
			overflow-x: auto;
		}
	}
</style>
