<template>
	<a
		v-if="href"
		:href="href"
		:title="label"
		:aria-label="label"
		class="relative z-10 inline-flex size-8 shrink-0 items-center justify-center rounded-6 align-middle text-ink-gray-6 hover:bg-surface-gray-2 hover:text-ink-gray-9 focus-visible:ring-2"
		target="_blank"
		rel="noopener noreferrer"
		referrerpolicy="no-referrer"
		@click.stop
	>
		<span class="lucide-external-link size-4" aria-hidden="true" />
	</a>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { safeUrl } from '@/utils/safeUrl'

const props = defineProps<{ source?: { url: string; label: string } }>()
const href = computed(() => {
	const url = props.source?.url
	return url?.startsWith('https://') ? safeUrl(url) : undefined
})
const label = computed(
	() => `Открыть источник · ${props.source?.label} (в новой вкладке)`,
)
</script>
