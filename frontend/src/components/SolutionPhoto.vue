<template>
	<span
		v-if="state !== 'ready'"
		role="status"
		class="grid min-h-20 place-items-center overflow-hidden break-all text-sm text-ink-gray-6"
	>
		{{ state === 'failed' ? file.file_name : 'Загрузка…' }}
	</span>
	<img
		v-else
		:src="previewUrl || safeUrl(file.file_url)"
		:alt="file.file_name"
		@error="onError"
	/>
</template>

<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { safeUrl } from '@/utils/safeUrl'
import { acquirePreview } from '@/utils/heicPreview'

const props = defineProps<{ file: { file_url: string; file_name: string } }>()
const emit = defineEmits(['error'])
const state = ref<'ready' | 'loading' | 'failed'>('ready')
const previewUrl = ref<string>()
let preview: ReturnType<typeof acquirePreview> | undefined

function reset() {
	preview?.release()
	preview = undefined
	if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
	previewUrl.value = undefined
	state.value = 'ready'
}
watch(() => props.file.file_url, reset)
onUnmounted(reset)

// Give the browser the first try, including native HEIC support and lazy loading.
async function onError() {
	const original = safeUrl(props.file.file_url)
	if (preview || !original || !/\.hei[cf]$/i.test(props.file.file_name)) {
		emit('error')
		return
	}
	state.value = 'loading'
	const request = acquirePreview(original)
	preview = request
	try {
		const jpeg = await request.jpeg
		if (request !== preview) return
		previewUrl.value = URL.createObjectURL(jpeg)
		state.value = 'ready'
	} catch {
		if (request !== preview) return
		reset()
		state.value = 'failed'
		emit('error')
	}
}
</script>
