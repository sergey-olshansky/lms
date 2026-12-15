<template>
	<span class="hw-state" role="status">
		<span :class="icon" aria-hidden="true" />
		{{ work.cancelled ? __('Recalled') : homeworkStatus(work.status, work.needs_revision) }}
	</span>
</template>

<script setup>
import { computed } from 'vue'
import { homeworkStatus } from '@/utils/homeworkUI'
const props = defineProps({ work: { type: Object, required: true } })
const icon = computed(() => {
	if (props.work.cancelled || props.work.needs_revision) return 'lucide-undo-2'
	return {
		'To Do': 'lucide-circle',
		'In Progress': 'lucide-circle-dot',
		Review: 'lucide-clock',
		Done: 'lucide-circle-check',
	}[props.work.status]
})
</script>
