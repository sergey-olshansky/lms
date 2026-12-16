<template>
	<section v-if="visible" class="homework-note" data-testid="homework-comment">
		<h2>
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
import '@/styles/homework.css'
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
.homework-note :deep(img) { max-width: 100%; height: auto; }
.homework-note :deep(a) { color: var(--hw-active); text-decoration: underline; }
.homework-note :deep(ol) { list-style: decimal; }
.homework-note :deep(ul) { list-style: disc; }
.homework-note :deep(:is(ul, ol)) { padding-inline-start: 24px; }
.homework-note :deep(p + p) { margin-top: 8px; }
.hw-details-rich { overflow-x: auto; }
</style>
