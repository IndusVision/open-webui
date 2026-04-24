<script lang="ts">
	import { WEBUI_BASE_URL } from '$lib/constants';

	export let className = 'size-8';
	export let src = `${WEBUI_BASE_URL}/static/favicon.png`;

	const brandedModelProfileImage = `${WEBUI_BASE_URL}/assets/images/chatbot_logo.png`;

	$: resolvedSrc = src.includes('/models/model/profile/image')
		? brandedModelProfileImage
		: src === ''
			? `${WEBUI_BASE_URL}/static/favicon.png`
			: src.startsWith(WEBUI_BASE_URL) ||
				  src.startsWith('https://www.gravatar.com/avatar/') ||
				  src.startsWith('data:') ||
				  src.startsWith('/')
				? src
				: `${WEBUI_BASE_URL}/user.png`;
</script>

<img
	aria-hidden="true"
	src={resolvedSrc}
	class=" {className} object-contain rounded-full"
	alt="profile"
	draggable="false"
/>
