<script lang="ts">
	import { goto } from '$app/navigation';
	import {
		deleteApp as deleteAppRequest,
		createApp as createAppRequest,
		getApps as getAppsRequest,
		updateApp as updateAppRequest
	} from '$lib/apis/apps';
	import { models, user } from '$lib/stores';
	import { onMount } from 'svelte';
	import GarbageBin from '$lib/components/icons/GarbageBin.svelte';
	import Plus from '$lib/components/icons/Plus.svelte';
	import XMark from '$lib/components/icons/XMark.svelte';
	import { defaultAtsApp, loadApps, saveApps, type IndusApp } from './appsStore';

	let apps: IndusApp[] = [defaultAtsApp];
	let selectedAppId = defaultAtsApp.id;
	let editingApp: IndusApp = { ...defaultAtsApp };
	let activeView: 'admin' | 'user' = 'user';
	let showCreateModal = false;
	let createForm: IndusApp = { ...defaultAtsApp };
	let isLoading = true;
	let saveStatus = '';

	$: isAdmin = $user?.role === 'admin';
	$: selectedApp = apps.find((app) => app.id === selectedAppId) ?? apps[0];
	$: availableModels = ($models ?? []).map((model) => ({
		value: model.id,
		label: model.name || model.id
	}));
	$: if (!editingApp?.modelId && availableModels.length > 0) {
		editingApp = { ...editingApp, modelId: availableModels[0].value };
	}

	const getToken = () => (typeof localStorage === 'undefined' ? '' : (localStorage.token ?? ''));

	const setApps = (nextApps: IndusApp[]) => {
		apps = nextApps.length > 0 ? nextApps : [defaultAtsApp];
		selectedAppId = apps.some((app) => app.id === selectedAppId)
			? selectedAppId
			: (apps[0]?.id ?? defaultAtsApp.id);
		editingApp = { ...(apps.find((app) => app.id === selectedAppId) ?? apps[0] ?? defaultAtsApp) };
		saveApps(apps);
	};

	const syncSelection = () => {
		selectedAppId = apps.some((app) => app.id === selectedAppId)
			? selectedAppId
			: (apps[0]?.id ?? defaultAtsApp.id);
		editingApp = { ...(apps.find((app) => app.id === selectedAppId) ?? apps[0] ?? defaultAtsApp) };
	};

	const loadAppHub = async () => {
		isLoading = true;
		saveStatus = '';

		try {
			setApps(await getAppsRequest(getToken()));
		} catch (error) {
			console.error(error);
			setApps(loadApps());
			saveStatus = 'Showing local preview data.';
		} finally {
			isLoading = false;
		}
	};

	onMount(() => {
		activeView = $user?.role === 'admin' ? 'admin' : 'user';
		loadAppHub();
	});

	const selectApp = (app: IndusApp) => {
		selectedAppId = app.id;
		editingApp = { ...app };
	};

	const saveEditingApp = async () => {
		const nextApp = {
			...editingApp,
			name: editingApp.name.trim() || defaultAtsApp.name,
			description: editingApp.description.trim() || defaultAtsApp.description,
			updatedAt: Date.now()
		};

		try {
			const savedApp = await updateAppRequest(getToken(), nextApp.id, nextApp);
			setApps(apps.map((app) => (app.id === savedApp.id ? savedApp : app)));
			saveStatus = 'Saved.';
		} catch (error) {
			console.error(error);
			setApps(apps.map((app) => (app.id === nextApp.id ? { ...nextApp } : app)));
			saveStatus = 'Saved locally.';
		}
	};

	const openCreateModal = () => {
		createForm = {
			...defaultAtsApp,
			id: `ats-screener-${Date.now()}`,
			modelId: availableModels[0]?.value ?? defaultAtsApp.modelId,
			updatedAt: Date.now()
		};
		showCreateModal = true;
	};

	const createApp = async () => {
		const app = {
			...createForm,
			name: createForm.name.trim() || defaultAtsApp.name,
			description: createForm.description.trim() || defaultAtsApp.description,
			category: createForm.category.trim() || defaultAtsApp.category,
			tags: createForm.tags.length ? createForm.tags : defaultAtsApp.tags,
			status: 'Live' as const,
			updatedAt: Date.now()
		};

		let nextApp = app;
		try {
			nextApp = await createAppRequest(getToken(), app);
			saveStatus = 'App created.';
		} catch (error) {
			console.error(error);
			saveStatus = 'App created locally.';
		}

		setApps([nextApp, ...apps.filter((item) => item.id !== nextApp.id)]);
		showCreateModal = false;
		selectApp(nextApp);
		activeView = 'admin';
	};

	const deleteApp = async (app: IndusApp) => {
		if (app.id === defaultAtsApp.id) {
			saveStatus = 'The default ATS app cannot be deleted.';
			return;
		}

		const confirmed = window.confirm(`Delete "${app.name}"? This cannot be undone.`);
		if (!confirmed) {
			return;
		}

		try {
			await deleteAppRequest(getToken(), app.id);
			const nextApps = apps.filter((item) => item.id !== app.id);
			setApps(nextApps);
			syncSelection();
			saveStatus = 'App deleted.';
		} catch (error) {
			console.error(error);
			const nextApps = apps.filter((item) => item.id !== app.id);
			setApps(nextApps);
			syncSelection();
			saveStatus = 'App deleted locally.';
		}
	};

	const launchApp = (app: IndusApp) => {
		goto(`/apps/ats-screener?app=${encodeURIComponent(app.id)}`);
	};
</script>

<svelte:head>
	<title>Apps</title>
</svelte:head>

<div class="iv-apps-page">
	<header class="iv-apps-header">
		<div>
			<div class="iv-eyebrow">App Hub</div>
			<h1>Apps</h1>
			<p>{isAdmin ? 'Create, configure, preview, and launch user apps.' : 'Launch the apps assigned to your workspace.'}</p>
		</div>

		{#if isAdmin}
			<div class="iv-apps-actions">
				<div class="iv-segmented" aria-label="Apps view">
					<button class:active={activeView === 'admin'} on:click={() => (activeView = 'admin')}
						>Admin view</button
					>
					<button class:active={activeView === 'user'} on:click={() => (activeView = 'user')}
						>User preview</button
					>
				</div>
				<button class="iv-primary-button" on:click={openCreateModal}>
					<Plus className="size-4" />
					New app
				</button>
			</div>
		{/if}
	</header>

	{#if isLoading || saveStatus}
		<div class="iv-apps-status">
			{isLoading ? 'Loading apps...' : saveStatus}
		</div>
	{/if}

	{#if isAdmin && activeView === 'admin'}
		<section class="iv-admin-layout">
			<div class="iv-app-list-panel">
				<div class="iv-section-title">
					<span>HR & Recruiting</span>
					<span>{apps.length} app{apps.length === 1 ? '' : 's'}</span>
				</div>

				<div class="iv-admin-app-list">
					{#each apps as app}
						<div class="iv-admin-app-item">
							<button
								class:active={selectedAppId === app.id}
								class="iv-admin-app-select"
								on:click={() => selectApp(app)}
							>
								<div class="iv-app-icon">ATS</div>
								<div>
									<strong>{app.name}</strong>
									<span>{app.description}</span>
								</div>
								<small>{app.status}</small>
							</button>
							<div class="iv-app-list-meta">
								{#if app.id !== defaultAtsApp.id}
									<button
										type="button"
										class="iv-icon-button danger"
										aria-label={`Delete ${app.name}`}
										on:click={() => deleteApp(app)}
									>
										<GarbageBin className="size-4" />
									</button>
								{/if}
							</div>
						</div>
					{/each}
				</div>
			</div>

			<div class="iv-config-panel">
				<div class="iv-config-hero">
					<div class="iv-app-icon large">ATS</div>
					<div>
						<h2>{editingApp.name}</h2>
						<p>{editingApp.category} - {editingApp.modelId}</p>
						<div class="iv-tag-row">
							{#each editingApp.tags as tag}
								<span>{tag}</span>
							{/each}
							<span>{editingApp.status}</span>
						</div>
					</div>
					<div class="iv-config-actions">
						<button on:click={() => launchApp(editingApp)}>Preview</button>
						<button class="dark" on:click={saveEditingApp}>Save</button>
					</div>
				</div>

				<div class="iv-form-grid">
					<label>
						<span>App name</span>
						<input bind:value={editingApp.name} />
					</label>

					<label>
						<span>Model</span>
						<select bind:value={editingApp.modelId}>
							{#if availableModels.length === 0}
								<option value={editingApp.modelId}>{editingApp.modelId}</option>
							{:else}
								{#each availableModels as model}
									<option value={model.value}>{model.label}</option>
								{/each}
							{/if}
						</select>
					</label>

					<label class="wide">
						<span>Description</span>
						<textarea rows="4" bind:value={editingApp.description}></textarea>
					</label>

					<label class="wide">
						<span>System prompt</span>
						<textarea rows="6" bind:value={editingApp.systemPrompt}></textarea>
					</label>
				</div>
			</div>
		</section>
	{:else}
		<section class="iv-user-preview">
			<div class="iv-preview-banner">
				<div class="iv-app-icon">IV</div>
				<div>
					<strong>IndusVision AI</strong>
					<span>{isAdmin ? 'User preview' : 'Your apps'}</span>
				</div>
			</div>

			<div class="iv-section-title">
				<span>Your apps</span>
				<span>{apps.length} available</span>
			</div>

			<div class="iv-app-grid">
				{#each apps as app}
					<article class="iv-app-card">
						<div class="iv-app-card-top">
							<div class="iv-app-icon">ATS</div>
							<span>{app.status}</span>
						</div>
						<h2>{app.name}</h2>
						<p>{app.description}</p>
						<div class="iv-tag-row">
							{#each app.tags as tag}
								<span>{tag}</span>
							{/each}
						</div>
						<button on:click={() => launchApp(app)}>Launch</button>
					</article>
				{/each}
			</div>
		</section>
	{/if}
</div>

{#if showCreateModal}
	<div class="iv-modal-backdrop" role="presentation">
		<form
			class="iv-create-modal"
			role="dialog"
			aria-modal="true"
			on:submit|preventDefault={createApp}
			on:click|stopPropagation
			on:mousedown|stopPropagation
		>
			<div class="iv-modal-header">
				<h2>Create new app</h2>
				<button
					type="button"
					class="iv-icon-button"
					aria-label="Close create app window"
					on:click={() => (showCreateModal = false)}
				>
					<XMark className="size-4" />
				</button>
			</div>
			<label>
				<span>App name</span>
				<input bind:value={createForm.name} placeholder="e.g. ATS Screener" />
			</label>
			<label>
				<span>Description</span>
				<input bind:value={createForm.description} placeholder="What does this app do?" />
			</label>
			<label>
				<span>Category</span>
				<input bind:value={createForm.category} />
			</label>
			<label>
				<span>Model</span>
				<select bind:value={createForm.modelId}>
					{#if availableModels.length === 0}
						<option value={createForm.modelId}>{createForm.modelId}</option>
					{:else}
						{#each availableModels as model}
							<option value={model.value}>{model.label}</option>
						{/each}
					{/if}
				</select>
			</label>
			<div class="iv-modal-actions">
				<button type="button" on:click={() => (showCreateModal = false)}>Cancel</button>
				<button type="submit" class="dark">Create app</button>
			</div>
		</form>
	</div>
{/if}

<style>
	.iv-apps-page {
		width: 100%;
		height: 100%;
		overflow: auto;
		padding: 1.5rem;
		color: var(--iv-app-text);
	}

	.iv-apps-header,
	.iv-admin-layout,
	.iv-user-preview {
		max-width: 1180px;
		margin: 0 auto;
	}

	.iv-apps-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 1.25rem;
	}

	.iv-apps-status {
		max-width: 1180px;
		margin: -0.4rem auto 1rem;
		border: 1px solid var(--iv-border);
		border-radius: 0.85rem;
		background: color-mix(in oklab, var(--iv-surface-2) 82%, transparent);
		color: var(--iv-app-text-muted);
		padding: 0.7rem 0.9rem;
		font-size: 0.82rem;
		font-weight: 800;
	}

	.iv-eyebrow,
	.iv-section-title {
		color: var(--iv-app-text-muted);
		font-size: 0.78rem;
		font-weight: 800;
		text-transform: uppercase;
		letter-spacing: 0.08em;
	}

	h1 {
		margin-top: 0.2rem;
		font-size: clamp(2rem, 4vw, 3.8rem);
		line-height: 1;
		font-weight: 800;
	}

	p {
		color: var(--iv-app-text-muted);
	}

	.iv-apps-actions,
	.iv-segmented,
	.iv-primary-button,
	.iv-config-actions,
	.iv-modal-actions {
		display: flex;
		align-items: center;
		gap: 0.5rem;
	}

	.iv-segmented {
		padding: 0.25rem;
		border-radius: 999px;
		background: color-mix(in oklab, var(--iv-surface-2) 78%, transparent);
		border: 1px solid var(--iv-border);
	}

	button {
		cursor: pointer;
	}

	.iv-segmented button,
	.iv-primary-button,
	.iv-config-actions button,
	.iv-app-card button,
	.iv-modal-actions button {
		border-radius: 999px;
		border: 1px solid var(--iv-border);
		background: color-mix(in oklab, var(--iv-surface-2) 92%, transparent);
		padding: 0.62rem 1rem;
		font-weight: 800;
	}

	.iv-segmented button.active,
	.iv-primary-button,
	.iv-config-actions button.dark,
	.iv-modal-actions button.dark {
		background: var(--iv-accent-gradient);
		border-color: transparent;
		color: white;
	}

	.iv-admin-layout {
		display: grid;
		grid-template-columns: 340px minmax(0, 1fr);
		gap: 1rem;
	}

	.iv-app-list-panel,
	.iv-config-panel,
	.iv-user-preview,
	.iv-create-modal {
		background: color-mix(in oklab, var(--iv-surface-2) 94%, transparent);
		border: 1px solid var(--iv-border);
		border-radius: 1.25rem;
		box-shadow: var(--iv-shadow);
	}

	.iv-app-list-panel,
	.iv-config-panel,
	.iv-user-preview {
		padding: 1rem;
	}

	.iv-section-title {
		display: flex;
		justify-content: space-between;
		margin-bottom: 0.85rem;
	}

	.iv-admin-app-list {
		display: grid;
		gap: 0.6rem;
	}

	.iv-admin-app-item {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		gap: 0.5rem;
		align-items: center;
	}

	.iv-admin-app-select {
		display: grid;
		grid-template-columns: auto 1fr auto;
		gap: 0.75rem;
		align-items: center;
		text-align: left;
		border: 1px solid transparent;
		border-radius: 1rem;
		background: transparent;
		padding: 0.8rem;
	}

	.iv-admin-app-select:hover,
	.iv-admin-app-select.active {
		background: color-mix(in oklab, var(--iv-accent) 7%, var(--iv-surface-2));
		border-color: var(--iv-border);
	}

	.iv-admin-app-select small {
		justify-self: end;
	}

	.iv-admin-app-list strong,
	.iv-app-card h2,
	.iv-config-hero h2 {
		font-size: 1rem;
		font-weight: 900;
	}

	.iv-admin-app-list span,
	.iv-admin-app-list small,
	.iv-config-hero p {
		display: block;
		color: var(--iv-app-text-muted);
		font-size: 0.8rem;
	}

	.iv-app-list-meta {
		display: flex;
		align-items: center;
		gap: 0.5rem;
	}

	.iv-app-icon {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.15rem;
		height: 2.15rem;
		border-radius: 0.65rem;
		background: #d8f5e8;
		color: #08765a;
		font-size: 0.75rem;
		font-weight: 900;
	}

	.iv-app-icon.large {
		width: 3.2rem;
		height: 3.2rem;
	}

	.iv-config-hero {
		display: grid;
		grid-template-columns: auto 1fr auto;
		align-items: center;
		gap: 1rem;
		margin-bottom: 1rem;
		padding: 1rem;
		border-radius: 1rem;
		background: color-mix(in oklab, var(--iv-surface) 70%, transparent);
	}

	.iv-tag-row {
		display: flex;
		flex-wrap: wrap;
		gap: 0.35rem;
		margin-top: 0.55rem;
	}

	.iv-tag-row span,
	.iv-app-card-top span {
		border-radius: 999px;
		background: #c9f6de;
		color: #047857;
		padding: 0.16rem 0.48rem;
		font-size: 0.7rem;
		font-weight: 900;
	}

	.iv-form-grid {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 0.8rem;
	}

	label {
		display: grid;
		gap: 0.4rem;
	}

	label.wide {
		grid-column: 1 / -1;
	}

	label span {
		color: var(--iv-app-text-muted);
		font-size: 0.75rem;
		font-weight: 900;
		text-transform: uppercase;
		letter-spacing: 0.08em;
	}

	input,
	select,
	textarea {
		width: 100%;
		border: 1px solid var(--iv-border);
		border-radius: 0.9rem;
		background: color-mix(in oklab, var(--iv-surface) 82%, transparent);
		padding: 0.85rem;
		outline: none;
		color: var(--iv-app-text);
	}

	textarea {
		resize: vertical;
	}

	.iv-preview-banner {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		margin-bottom: 1rem;
		border-radius: 1rem;
		background: var(--iv-accent-gradient);
		color: white;
		padding: 1rem;
	}

	.iv-preview-banner span {
		display: block;
		color: rgba(255, 255, 255, 0.72);
		font-size: 0.82rem;
	}

	.iv-preview-banner .iv-app-icon {
		background: rgba(255, 255, 255, 0.16);
		color: white;
	}

	.iv-app-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 0.9rem;
	}

	.iv-app-card {
		display: grid;
		gap: 0.7rem;
		min-height: 14rem;
		border: 1px solid var(--iv-border);
		border-radius: 1.1rem;
		background: color-mix(in oklab, var(--iv-surface) 78%, transparent);
		padding: 1rem;
	}

	.iv-app-card-top {
		display: flex;
		align-items: center;
		justify-content: space-between;
	}

	.iv-app-card p {
		min-height: 2.5rem;
		font-size: 0.9rem;
	}

	.iv-app-card button {
		align-self: end;
	}

	.iv-modal-backdrop {
		position: fixed;
		inset: 0;
		z-index: 80;
		display: flex;
		align-items: center;
		justify-content: center;
		background: rgba(20, 18, 17, 0.52);
		backdrop-filter: blur(10px);
	}

	.iv-create-modal {
		display: grid;
		gap: 0.9rem;
		width: min(94vw, 560px);
		padding: 1.4rem;
	}

	.iv-modal-header {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 1rem;
	}

	.iv-create-modal h2 {
		margin-bottom: 0;
		font-size: 1.8rem;
		font-weight: 900;
	}

	.iv-create-modal label {
		margin-bottom: 0;
	}

	.iv-modal-actions {
		justify-content: flex-end;
		margin-top: 0.5rem;
	}

	.iv-icon-button {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 2.2rem;
		height: 2.2rem;
		padding: 0;
		border-radius: 999px;
		border: 1px solid var(--iv-border);
		background: color-mix(in oklab, var(--iv-surface-2) 92%, transparent);
		color: var(--iv-app-text-muted);
		flex-shrink: 0;
	}

	.iv-icon-button.danger:hover {
		background: color-mix(in oklab, #ef4444 16%, var(--iv-surface-2));
		color: #b91c1c;
	}

	@media (max-width: 980px) {
		.iv-apps-header,
		.iv-admin-layout,
		.iv-config-hero,
		.iv-form-grid {
			grid-template-columns: 1fr;
		}

		.iv-apps-header,
		.iv-apps-actions {
			align-items: stretch;
			flex-direction: column;
		}

		.iv-app-grid {
			grid-template-columns: 1fr;
		}
	}
</style>
