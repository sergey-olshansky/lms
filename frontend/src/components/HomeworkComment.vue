<template>
	<section v-if="visible" class="homework-note" data-testid="homework-comment">
		<h2 class="flex items-center gap-2">
			<span class="lucide-message-square-text size-4 shrink-0" aria-hidden="true" />
			{{ title || __('Teacher comment') }}
		</h2>
		<div
			v-if="rich"
			class="hw-details-rich"
			v-safe-html:rich="text"
			data-testid="homework-details-rich"
		></div>
		<p v-else class="whitespace-pre-wrap">{{ text }}</p>
	</section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
	title: String,
	text: { type: String, default: '' },
	formatted: Boolean,
})
const rich = computed(() => props.formatted && /<[a-z][\s\S]*>/i.test(props.text))
const visible = computed(() => {
	const value = props.text || ''
	if (!rich.value) return value.trim()
	return /<img\b/i.test(value) || value.replace(/<[^>]*>|&nbsp;/gi, '').trim()
})
</script>

<style scoped>
.homework-note {
	padding: 13px 16px;
	border-radius: 10px;
	border-inline-start: 4px solid #e6a530;
	background: #fff7e4;
	color: #412f19;
	font-size: 15px;
	line-height: 1.5;
	overflow-wrap: anywhere;
}
.homework-note h2 {
	color: #875000;
	font-size: 16px;
	font-weight: 700;
	margin-bottom: 5px;
}
.homework-note :deep(img) { max-width: 100%; height: auto; }
.homework-note :deep(a) { color: #075f65; text-decoration: underline; }
.homework-note :deep(ol) { list-style: decimal; }
.homework-note :deep(ul) { list-style: disc; }
.homework-note :deep(:is(ul, ol)) { padding-inline-start: 1.4em; }
.homework-note :deep(p + p) { margin-top: .5em; }
.hw-details-rich { overflow-x: auto; }
</style>
