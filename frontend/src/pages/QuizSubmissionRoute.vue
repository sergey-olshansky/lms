<template>
	<!-- Each attempt owns its document resource and its pending autosave. -->
	<QuizSubmission :key="submission" :submission="submission" />
</template>

<script setup>
import QuizSubmission from './QuizSubmission.vue'

defineProps({ submission: { type: String, required: true } })
</script>
