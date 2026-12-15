<template>
	<nav class="hw-ui workspace-tabs" :aria-label="__('Homework sections')">
		<template v-for="tab in tabs" :key="tab.label">
			<button v-if="tab.action && active === 'HomeworkExecution'" :aria-current="tab.selected ? 'page' : undefined"
				@click="emit(tab.action)">{{ tab.label }}</button>
			<router-link v-else :to="tab.to" :aria-current="tab.selected ? 'page' : undefined">{{ tab.label }}</router-link>
		</template>
	</nav>
</template>
<script setup>
import { computed } from 'vue'
import { homeworkStatus } from '@/utils/homeworkUI'
import '@/styles/homework.css'
const props = defineProps({
	active: { type: String, required: true },
	student: { type: String, default: '' },
	review: Boolean,
})
const emit = defineEmits(['assigned', 'queue'])
const tabs = computed(() => [
	{ label: __('Assigned homework'), selected: props.active === 'HomeworkExecution' && !props.review,
		action: 'assigned', to: { name: 'HomeworkExecution', query: { student: props.student || undefined } } },
	{ label: __('Homework templates'), selected: props.active === 'HomeworkLibrary',
		to: { name: 'HomeworkLibrary', query: { student: props.student || undefined } } },
	{ label: homeworkStatus('Review'), selected: props.review, action: 'queue',
		to: { name: 'HomeworkExecution', query: { status: 'Review' } } },
])
</script>
<style scoped>
.workspace-tabs { display: flex; flex-wrap: wrap; gap: 4px 24px; padding: 8px 24px 0 }
.workspace-tabs > * { display: inline-flex; align-items: center; min-height: 40px; color: var(--hw-muted); font-weight: 500; border-bottom: 2px solid transparent }
.workspace-tabs > :is([aria-current=page],:hover) { color: var(--hw-active); border-color: currentColor }
@media (max-width: 640px) { .workspace-tabs { padding-inline: 16px; gap: 4px 16px } }
</style>
