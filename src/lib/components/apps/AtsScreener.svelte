<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/stores';
	import {
		getAtsRuns,
		getAppById as getAppByIdRequest,
		type AtsAnalysisResult,
		type AtsAnalysisRun,
		type AtsCandidateResult
	} from '$lib/apis/apps';
	import { deleteFileById, getFileById, uploadFile } from '$lib/apis/files';
	import { generateOpenAIChatCompletion } from '$lib/apis/openai';
	import { WEBUI_BASE_URL } from '$lib/constants';
	import { models } from '$lib/stores';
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
		chatFile?: ChatFileReference;
	};

	type ChatFileReference = {
		type: 'file';
		file: unknown;
		id: string;
		url: string;
		name: string;
		collection_name?: string;
		status: 'uploaded';
		size?: number;
		content_type?: string;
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
	let jobDescription = '';
	let outputFormat: 'ranked' | 'detailed' = 'ranked';
	let viewedActionCandidate: CandidateRow | null = null;
	let actionDialogStyle = '--action-origin-x: 50vw; --action-origin-y: 50vh;';
	let jdChatFile: ChatFileReference | null = null;
	let deletingResumeKey = '';

	let candidates: CandidateRow[] = [];

	let resumes: ResumeItem[] = [];
	let analysisSummary = 'Upload resumes and run analysis to generate a summary.';

	$: availableModels = ($models ?? []).map((model) => ({
		value: model.id,
		label: model.name || model.id
	}));
	$: modelLabel =
		availableModels.find((model) => model.value === selectedModel)?.label || selectedModel || app.modelId;
	$: candidateCount = candidates.length || resumes.length;
	$: canAnalyse = jobDescription.trim().length > 0 && resumes.length > 0 && !isAnalysing;
	$: canExport = candidates.length > 0;

	const getToken = () => (typeof localStorage === 'undefined' ? '' : (localStorage.token ?? ''));

	const getResumePayload = async () => {
		const payload = await Promise.all(
			resumes.map(async (resume) => {
				if (resume.content?.trim() || !resume.id) {
					return {
						id: resume.id,
						name: resume.name,
						content: resume.content
					};
				}

				try {
					const stored = await getFileById(getToken(), resume.id);
					return {
						id: resume.id,
						name: resume.name,
						content: stored?.data?.content ?? resume.content
					};
				} catch (error) {
					console.error(error);
					return {
						id: resume.id,
						name: resume.name,
						content: resume.content
					};
				}
			})
		);

		resumes = resumes.map((resume, index) => ({
			...resume,
			content: payload[index]?.content ?? resume.content
		}));

		return payload;
	};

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
		viewedActionCandidate = null;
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

	const readFallbackText = async (file: File) => {
		try {
			return await file.text();
		} catch {
			return '';
		}
	};

	const toChatFileReference = (uploaded, file: File): ChatFileReference => ({
		type: 'file',
		file: uploaded,
		id: uploaded.id,
		url: `${uploaded.id}`,
		name: file.name,
		collection_name: uploaded?.meta?.collection_name || uploaded?.collection_name || '',
		status: 'uploaded',
		size: file.size,
		content_type: uploaded?.meta?.content_type || uploaded?.content_type || file.type
	});

	const uploadAndExtractFile = async (file: File, kind: 'job-description' | 'resume') => {
		try {
			const uploaded = await uploadFile(getToken(), file, { app_id: app.id, kind }, true);
			const stored = await getFileById(getToken(), uploaded.id);
			return {
				id: uploaded.id,
				name: file.name,
				content: stored?.data?.content ?? uploaded?.data?.content ?? '',
				chatFile: toChatFileReference(uploaded, file)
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
		jdChatFile = uploaded.chatFile ?? null;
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
		isUploadingResume = false;
		resumeFileInput.value = '';
	};

	const isFileNotFoundError = (error: unknown) =>
		String(typeof error === 'object' ? JSON.stringify(error) : error)
			.toLowerCase()
			.includes('could not find');

	const removeResume = async (resume: ResumeItem, index: number) => {
		const key = resume.id ?? `${resume.name}-${index}`;
		deletingResumeKey = key;
		atsError = '';

		try {
			if (resume.id) {
				try {
					await deleteFileById(getToken(), resume.id);
				} catch (error) {
					if (!isFileNotFoundError(error)) {
						throw error;
					}
					console.warn('Resume file was already missing from storage:', resume.id);
				}
			}

			const remainingResumes = resumes.filter((_, itemIndex) => itemIndex !== index);
			resumes = remainingResumes;
			candidates = [];
			viewedActionCandidate = null;
			analysisSummary =
				remainingResumes.length > 0
					? 'Resume deleted. Run analysis again to refresh candidate rankings.'
					: 'Upload resumes and run analysis to generate a summary.';
		} catch (error) {
			console.error(error);
			atsError = 'Could not delete the resume. Please try again.';
		} finally {
			deletingResumeKey = '';
		}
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

	const viewAction = (candidate: CandidateRow, event: MouseEvent) => {
		const button = event.currentTarget as HTMLElement;
		const rect = button.getBoundingClientRect();
		actionDialogStyle = `--action-origin-x: ${rect.left + rect.width / 2}px; --action-origin-y: ${
			rect.top + rect.height / 2
		}px;`;
		viewedActionCandidate = candidate;
	};

	const getExportTimestamp = () => new Date().toISOString().replace(/[:.]/g, '-');

	const downloadBlob = (blob: Blob, filename: string) => {
		const url = URL.createObjectURL(blob);
		const link = document.createElement('a');
		link.href = url;
		link.download = filename;
		document.body.appendChild(link);
		link.click();
		link.remove();
		URL.revokeObjectURL(url);
	};

	const csvValue = (value: string | number | undefined) =>
		`"${String(value ?? '').replace(/"/g, '""')}"`;

	const asText = (value: unknown, fallback = '') => {
		if (Array.isArray(value)) {
			return value.map((item) => String(item).trim()).filter(Boolean).join(', ') || fallback;
		}
		if (value && typeof value === 'object') {
			return (
				Object.entries(value)
					.map(([key, item]) => `${key}: ${item}`)
					.join(', ') || fallback
			);
		}
		return String(value ?? '').trim() || fallback;
	};

	const parseJsonFromModel = (content: string) => {
		const cleaned = content
			.trim()
			.replace(/^```(?:json)?\s*/i, '')
			.replace(/\s*```$/i, '');

		try {
			return JSON.parse(cleaned);
		} catch {
			const match = cleaned.match(/\{[\s\S]*\}/);
			if (match) {
				return JSON.parse(match[0]);
			}
		}

		throw new Error('Model did not return valid ATS JSON.');
	};

	const normalizeAnalysisResult = (result): AtsAnalysisResult => {
		const candidates = Array.isArray(result?.candidates) ? result.candidates : [];

		return {
			candidates: candidates.map((candidate, index) => {
				const score = Math.max(0, Math.min(100, Number.parseInt(candidate?.score ?? 0, 10) || 0));
				return {
					rank: index + 1,
					name: asText(candidate?.name, `Candidate ${index + 1}`),
					role: asText(candidate?.role, 'Uploaded resume'),
					score,
					strengths: asText(candidate?.strengths, 'No clear strengths returned by model'),
					gaps: asText(candidate?.gaps, 'No clear gaps returned by model'),
					action: asText(candidate?.action, 'Review candidate details')
				};
			}),
			summary: asText(
				result?.summary,
				'Analysis completed. Review each candidate before making a decision.'
			)
		};
	};

	const extractCompletionContent = (response) =>
		response?.choices?.[0]?.message?.content ??
		response?.choices?.[0]?.text ??
		response?.message?.content ??
		response?.content ??
		'';

	const getAtsChatFiles = () => {
		const files = [
			...(jdChatFile ? [jdChatFile] : []),
			...resumes.map((resume) => resume.chatFile).filter(Boolean)
		];

		return files.length > 0 ? files : undefined;
	};

	const postAtsCompleted = async (payload: AtsAnalysisResult): Promise<AtsAnalysisResult> => {
		const completedPayload = {
			candidates: payload.candidates,
			summary: payload.summary
		};

		const response = await fetch(`${WEBUI_BASE_URL}/api/chat/completed`, {
			method: 'POST',
			headers: {
				Accept: 'application/json',
				'Content-Type': 'application/json',
				authorization: `Bearer ${getToken()}`
			},
			body: JSON.stringify(completedPayload)
		});

		if (!response.ok) {
			const error = await response.json().catch(() => null);
			throw error?.detail ?? error?.message ?? `Completed endpoint failed with status ${response.status}`;
		}

		return normalizeAnalysisResult(await response.json());
	};

	const analyzeWithChatApi = async (resumePayload) => {
		const prompt = [
			'Analyse the uploaded job description and resumes like an ATS screener.',
			'Use only the uploaded resumes listed below. Do not invent, add, or rename candidates.',
			'Return strictly JSON with keys: candidates, summary.',
			'Each candidate must have rank, name, role, score, strengths, gaps, action.',
			'score must be 0-100. strengths, gaps, and action must be concise strings, not arrays.',
			'If a file has no extracted text, mention extraction failed and score it low.',
			'',
			`Job description file: ${jdFileName || 'Pasted job description'}`,
			`Job description text:\n${jobDescription}`,
			'',
			`Resumes:\n${resumePayload
				.map(
					(resume, index) =>
						`${index + 1}. ${resume.name}\n${resume.content || 'NO_EXTRACTED_TEXT_AVAILABLE'}`
				)
				.join('\n\n')}`
		].join('\n');

		const response = await generateOpenAIChatCompletion(getToken(), {
			stream: false,
			model: selectedModel,
			messages: [
				{ role: 'system', content: app.systemPrompt },
				{ role: 'user', content: prompt }
			],
			files: getAtsChatFiles(),
			metadata: { task: 'ats_analysis', app_id: app.id }
		});

		const result = normalizeAnalysisResult(parseJsonFromModel(extractCompletionContent(response)));
		return postAtsCompleted(result);
	};

	const exportCsv = () => {
		if (!canExport) {
			atsError = 'Run analysis before exporting candidate results.';
			return;
		}

		const headers = ['Rank', 'Candidate', 'Role', 'Score', 'Key strengths', 'Gaps', 'Action'];
		const rows = candidates.map((candidate) => [
			candidate.rank,
			candidate.name,
			candidate.role,
			candidate.score,
			candidate.strengths,
			candidate.gaps,
			candidate.action
		]);
		const csv = [headers, ...rows].map((row) => row.map(csvValue).join(',')).join('\n');
		downloadBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), `ats-results-${getExportTimestamp()}.csv`);
	};

	const exportPdf = async () => {
		if (!canExport) {
			atsError = 'Run analysis before exporting candidate results.';
			return;
		}

		const { jsPDF } = await import('jspdf');
		const doc = new jsPDF({ unit: 'pt', format: 'a4' });
		const pageWidth = doc.internal.pageSize.getWidth();
		const pageHeight = doc.internal.pageSize.getHeight();
		const margin = 42;
		const contentWidth = pageWidth - margin * 2;
		let y = margin;

		const addText = (text: string, size = 10, isBold = false, spacing = 14, width = contentWidth) => {
			doc.setFont('helvetica', isBold ? 'bold' : 'normal');
			doc.setFontSize(size);
			const lines = doc.splitTextToSize(text || '-', width);
			for (const line of lines) {
				if (y > pageHeight - margin) {
					doc.addPage();
					y = margin;
				}
				doc.text(line, margin, y);
				y += spacing;
			}
		};

		const ensurePageSpace = (height: number) => {
			if (y + height > pageHeight - margin) {
				doc.addPage();
				y = margin;
			}
		};

		const tableColumns = [
			{ label: 'Rank', key: 'rank', width: 34 },
			{ label: 'Candidate', key: 'candidate', width: 86 },
			{ label: 'Role', key: 'role', width: 78 },
			{ label: 'Score', key: 'score', width: 42 },
			{ label: 'Key strengths', key: 'strengths', width: 126 },
			{ label: 'Gaps', key: 'gaps', width: 86 },
			{ label: 'Action', key: 'action', width: 58 }
		] as const;

		const drawTableHeader = () => {
			ensurePageSpace(24);
			let x = margin;
			doc.setFillColor(229, 242, 251);
			doc.setDrawColor(176, 198, 214);
			doc.rect(margin, y, contentWidth, 24, 'FD');
			doc.setFont('helvetica', 'bold');
			doc.setFontSize(8);
			tableColumns.forEach((column) => {
				doc.text(column.label, x + 4, y + 15);
				x += column.width;
			});
			y += 24;
		};

		const drawCandidateTable = () => {
			drawTableHeader();
			doc.setFont('helvetica', 'normal');
			doc.setFontSize(8);

			candidates.forEach((candidate) => {
				const row = {
					rank: String(candidate.rank),
					candidate: candidate.name,
					role: candidate.role,
					score: `${candidate.score}/100`,
					strengths: candidate.strengths,
					gaps: candidate.gaps,
					action: candidate.action
				};
				const cellLines = tableColumns.map((column) =>
					doc.splitTextToSize(row[column.key] || '-', column.width - 8)
				);
				const rowHeight = Math.max(28, Math.max(...cellLines.map((lines) => lines.length)) * 10 + 12);

				if (y + rowHeight > pageHeight - margin) {
					doc.addPage();
					y = margin;
					drawTableHeader();
				}

				let x = margin;
				doc.setDrawColor(214, 202, 186);
				doc.rect(margin, y, contentWidth, rowHeight);
				cellLines.forEach((lines, index) => {
					const column = tableColumns[index];
					if (index > 0) {
						doc.line(x, y, x, y + rowHeight);
					}
					doc.text(lines, x + 4, y + 12, {
						maxWidth: column.width - 8,
						lineHeightFactor: 1.15
					});
					x += column.width;
				});
				y += rowHeight;
			});
		};

		addText(app.name, 18, true, 22);
		addText(`Model: ${modelLabel}`, 10, false, 16);
		addText(`Generated: ${new Date().toLocaleString()}`, 10, false, 18);
		addText('Analysis summary', 12, true, 18);
		addText(analysisSummary, 10, false, 16);
		y += 12;
		addText('Candidate results', 12, true, 18);
		drawCandidateTable();

		doc.save(`ats-results-${getExportTimestamp()}.pdf`);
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
			const result = await analyzeWithChatApi(await getResumePayload());

			applyAnalysisResult(result);
		} catch (error) {
			console.error(error);
			atsError =
				typeof error === 'string'
					? error
					: error?.message || 'Model analysis did not run. Please check the selected model and backend logs.';
		} finally {
			isAnalysing = false;
		}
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
				<textarea
					bind:value={jobDescription}
					placeholder="Paste role responsibilities, required skills, experience, and must-have qualifications..."
				></textarea>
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
					{#each resumes as resume, index}
						<div class="iv-resume-item">
							<span class="doc">Doc</span>
							<strong>{resume.name}</strong>
							<small class={resume.tone}>{resume.score ? `${resume.score}%` : 'Ready'}</small>
							<button
								type="button"
								class="iv-resume-delete"
								aria-label={`Delete ${resume.name}`}
								title="Delete resume"
								disabled={deletingResumeKey === (resume.id ?? `${resume.name}-${index}`)}
								on:click={() => removeResume(resume, index)}
							>
								{deletingResumeKey === (resume.id ?? `${resume.name}-${index}`) ? 'Deleting' : 'Delete'}
							</button>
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
				<button on:click={runAnalysis} disabled={!canAnalyse}>
					{isAnalysing ? 'Analysing...' : candidates.length ? 'Re-analyse' : 'Analyse candidates'}
				</button>
			</div>

			{#if atsError}
				<div class="iv-error-banner">{atsError}</div>
			{/if}

			<section class="iv-output-card" aria-label="Output format">
				<div>
					<h2>Output format</h2>
					<p>Choose how the ATS results appear on this screen.</p>
				</div>
				<div class="iv-output-toggle">
					<button
						class:active={outputFormat === 'ranked'}
						on:click={() => (outputFormat = 'ranked')}
					>
						Ranked table
					</button>
					<button
						class:active={outputFormat === 'detailed'}
						on:click={() => (outputFormat = 'detailed')}
					>
						Detailed report
					</button>
				</div>
			</section>

			<section class="iv-export-card" aria-label="Export results">
				<div>
					<h2>Export</h2>
					<p>Download the current ATS analysis results.</p>
				</div>
				<div class="iv-export-actions">
					<button on:click={exportPdf} disabled={!canExport}>Export PDF</button>
					<button on:click={exportCsv} disabled={!canExport}>Export CSV</button>
				</div>
			</section>

			<section class="iv-results-card">
				<div class="iv-section-row">
					<h2>{outputFormat === 'ranked' ? 'Screening results' : 'Detailed report'}</h2>
					<span>{outputFormat === 'ranked' ? 'Ranked by overall fit score' : 'Candidate fit breakdown'}</span>
				</div>

				{#if outputFormat === 'ranked'}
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
								<button
									class="iv-view-action"
									class:primary={candidate.rank === 1}
									aria-label={`View recommended action for ${candidate.name}`}
									on:click={(event) => viewAction(candidate, event)}
								>
									View
								</button>
							</div>
						{/each}
						{#if candidates.length === 0}
							<div class="iv-empty-results">Upload resumes and run analysis to generate ranked results.</div>
						{/if}
					</div>
				{:else}
					<div class="iv-detailed-report">
						{#each candidates as candidate}
							<article>
								<div class="candidate">
									<span class="rank">{candidate.rank}</span>
									<span class="avatar {candidate.tone}">{candidate.initials}</span>
									<div>
										<strong>{candidate.name}</strong>
										<small>{candidate.role}</small>
									</div>
								</div>
								<span class="score {candidate.tone}">{candidate.score}/100</span>
								<div>
									<strong>Key strengths</strong>
									<p>{candidate.strengths}</p>
								</div>
								<div>
									<strong>Gaps</strong>
									<p>{candidate.gaps}</p>
								</div>
								<button
									class="iv-view-action"
									class:primary={candidate.rank === 1}
									aria-label={`View recommended action for ${candidate.name}`}
									on:click={(event) => viewAction(candidate, event)}
								>
									View
								</button>
							</article>
						{/each}
						{#if candidates.length === 0}
							<div class="iv-empty-results">Upload resumes and run analysis to generate a detailed report.</div>
						{/if}
					</div>
				{/if}
			</section>

			<section class="iv-summary-card">
				<strong>Analysis summary</strong>
				<p>{analysisSummary}</p>
			</section>
		</main>
	</div>

	{#if viewedActionCandidate}
		<div
			class="iv-action-backdrop"
			role="presentation"
			on:click={() => (viewedActionCandidate = null)}
		>
			<section
				class="iv-action-dialog"
				role="dialog"
				aria-modal="true"
				aria-label="Recommended action"
				style={actionDialogStyle}
				on:click|stopPropagation
			>
				<div class="iv-section-row">
					<div>
						<h2>Recommended action</h2>
						<p>{viewedActionCandidate.name} - {viewedActionCandidate.score}/100</p>
					</div>
					<button class="iv-icon-button" aria-label="Close action details" on:click={() => (viewedActionCandidate = null)}>
						x
					</button>
				</div>
				<p class="iv-action-text">{viewedActionCandidate.action}</p>
			</section>
		</div>
	{/if}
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
		.iv-detailed-report button,
		.iv-upload-button,
		.iv-output-toggle button,
		.iv-export-actions button {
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
		box-shadow: 0 0.8rem 1.6rem rgba(8, 118, 90, 0.16);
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
		grid-template-columns: minmax(260px, 320px) minmax(560px, 1fr);
		min-height: calc(100% - 4.1rem);
	}

	.iv-input-panel,
	.iv-results-panel {
		padding: 1rem;
	}

	.iv-input-panel {
		background: color-mix(in oklab, var(--iv-surface) 74%, transparent);
	}

	.iv-input-panel {
		border-right: 1px solid var(--iv-border);
	}

	.iv-input-panel section,
	.iv-output-card,
	.iv-export-card,
	.iv-results-card,
	.iv-summary-card {
		display: grid;
		gap: 0.75rem;
	}

	.iv-input-panel section {
		border: 1px solid var(--iv-border);
		border-radius: 1rem;
		background: color-mix(in oklab, var(--iv-surface-2) 88%, transparent);
		padding: 1rem;
		box-shadow: 0 1rem 2rem rgba(48, 39, 29, 0.035);
	}

	textarea {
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
		line-height: 1.5;
	}

	textarea:focus {
		border-color: #7bc8b5;
		box-shadow: 0 0 0 3px rgba(123, 200, 181, 0.18);
	}

	.iv-upload-button {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.4rem;
		padding: 0.75rem;
		transition:
			transform 160ms ease,
			border-color 160ms ease,
			background 160ms ease;
	}

	.iv-upload-button:hover:not(:disabled),
	.iv-results-banner button:hover:not(:disabled),
	.iv-output-toggle button:hover:not(:disabled),
	.iv-export-actions button:hover:not(:disabled),
	.iv-table-row button:hover:not(:disabled),
	.iv-detailed-report button:hover:not(:disabled) {
		transform: translateY(-1px);
		border-color: #7bc8b5;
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
		max-height: 18rem;
		overflow: auto;
	}

	.iv-resume-item {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto auto;
		align-items: center;
		gap: 0.55rem;
		border: 1px solid var(--iv-border);
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface-2) 86%, transparent);
		padding: 0.8rem;
	}

	.iv-resume-item strong {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.iv-resume-delete {
		border-color: #f1c6bd;
		background: #fff1ee;
		color: #a33b2f;
		padding: 0.38rem 0.55rem;
		font-size: 0.72rem;
		font-weight: 800;
		line-height: 1;
		white-space: nowrap;
		transition:
			transform 160ms ease,
			border-color 160ms ease,
			background 160ms ease;
	}

	.iv-resume-delete:hover:not(:disabled) {
		transform: translateY(-1px);
		border-color: #dc7b6f;
		background: #ffe5e0;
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
		border: 1px solid #b8dfd2;
		background: #ddf4ec;
		padding: 1rem;
		box-shadow: 0 1.2rem 2.2rem rgba(8, 118, 90, 0.08);
	}

	.iv-results-banner h2 {
		color: #08765a;
	}

	.iv-results-card,
	.iv-output-card,
	.iv-export-card,
	.iv-summary-card {
		border: 1px solid var(--iv-border);
		border-radius: 1rem;
		background: color-mix(in oklab, var(--iv-surface-2) 90%, transparent);
		padding: 1rem;
		box-shadow: 0 1rem 2.2rem rgba(48, 39, 29, 0.035);
	}

	.iv-output-card {
		grid-template-columns: 1fr auto;
		align-items: center;
		margin-bottom: 1rem;
		background: color-mix(in oklab, var(--iv-surface-2) 88%, transparent);
	}

	.iv-export-card {
		grid-template-columns: 1fr auto;
		align-items: center;
		margin-bottom: 1rem;
	}

	.iv-export-actions {
		display: grid;
		grid-template-columns: repeat(2, minmax(7.5rem, 1fr));
		gap: 0.5rem;
	}

	.iv-export-actions button {
		padding: 0.7rem 0.95rem;
		transition:
			transform 160ms ease,
			border-color 160ms ease,
			background 160ms ease;
	}

	.iv-output-toggle {
		display: grid;
		grid-template-columns: repeat(2, minmax(8.5rem, 1fr));
		gap: 0.25rem;
		border: 1px solid var(--iv-border);
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface) 78%, transparent);
		padding: 0.25rem;
	}

	.iv-output-toggle button {
		border-color: transparent;
		border-radius: 0.65rem;
		background: transparent;
		padding: 0.62rem 0.8rem;
		color: var(--iv-app-text-muted);
		text-align: center;
	}

	.iv-output-toggle button.active {
		border-color: #a8cdee;
		background: #ddecfb;
		color: #2167a7;
		box-shadow: 0 0.4rem 0.9rem rgba(33, 103, 167, 0.08);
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
		border-radius: 0.7rem;
	}

	.iv-table-row:hover {
		background: color-mix(in oklab, var(--iv-surface) 72%, transparent);
	}

	.iv-empty-results,
	.iv-error-banner {
		border-radius: 0.8rem;
		padding: 1rem;
		color: var(--iv-app-text-muted);
		font-size: 0.84rem;
		font-weight: 800;
	}

	.iv-empty-results {
		border: 1px dashed var(--iv-border);
		background: color-mix(in oklab, var(--iv-surface) 82%, transparent);
		text-align: center;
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

	.iv-table-row button,
	.iv-detailed-report button {
		padding: 0.48rem 0.8rem;
	}

	.iv-view-action {
		width: 4.75rem;
		justify-self: start;
		text-align: center;
	}

	.iv-table-row button.primary,
	.iv-detailed-report button.primary {
		background: var(--iv-accent-gradient);
		color: white;
	}

	.iv-detailed-report {
		display: grid;
		gap: 0.8rem;
	}

	.iv-detailed-report article {
		display: grid;
		grid-template-columns: 1.4fr auto 1.3fr 1.1fr auto;
		align-items: center;
		gap: 0.8rem;
		border: 1px solid var(--iv-border);
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface) 72%, transparent);
		padding: 0.85rem;
	}

	.iv-detailed-report article:hover {
		border-color: color-mix(in oklab, var(--iv-border) 68%, #7bc8b5);
		background: color-mix(in oklab, var(--iv-surface-2) 92%, transparent);
	}

	.iv-detailed-report article p {
		margin-top: 0.2rem;
	}

	.iv-summary-card {
		margin-top: 1rem;
		background: #e4f1fb;
		color: #16456d;
	}

	.iv-summary-card p {
		color: #16456d;
	}

	.iv-action-backdrop {
		position: fixed;
		inset: 0;
		z-index: 20;
		display: grid;
		place-items: center;
		background: rgba(24, 20, 16, 0.28);
		padding: 1rem;
		backdrop-filter: blur(2px);
		animation: iv-action-backdrop-in 180ms ease-out;
	}

	.iv-action-dialog {
		display: grid;
		gap: 1rem;
		width: min(28rem, 100%);
		border: 1px solid var(--iv-border);
		border-radius: 1rem;
		background: color-mix(in oklab, var(--iv-surface-2) 96%, white);
		padding: 1rem;
		box-shadow: 0 1.5rem 4rem rgba(24, 20, 16, 0.24);
		transform-origin: center;
		animation: iv-action-dialog-in 280ms cubic-bezier(0.2, 0.9, 0.18, 1);
	}

	.iv-action-dialog .iv-icon-button {
		font-size: 0.95rem;
		line-height: 1;
	}

	.iv-action-text {
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface) 82%, transparent);
		color: var(--iv-app-text);
		font-size: 0.95rem;
		font-weight: 800;
		line-height: 1.5;
		padding: 1rem;
	}

	@keyframes iv-action-backdrop-in {
		from {
			opacity: 0;
		}
		to {
			opacity: 1;
		}
	}

	@keyframes iv-action-dialog-in {
		from {
			opacity: 0;
			transform: translate(
					calc(var(--action-origin-x, 50vw) - 50vw),
					calc(var(--action-origin-y, 50vh) - 50vh)
				)
				scale(0.18);
		}
		60% {
			opacity: 1;
		}
		to {
			opacity: 1;
			transform: translate(0, 0) scale(1);
		}
	}

	@media (max-width: 1180px) {
		.iv-ats-grid {
			grid-template-columns: 1fr;
		}

		.iv-input-panel {
			border: 0;
		}

		.iv-table {
			overflow-x: auto;
		}

		.iv-detailed-report article,
		.iv-output-card,
		.iv-export-card {
			grid-template-columns: 1fr;
		}
	}
</style>
