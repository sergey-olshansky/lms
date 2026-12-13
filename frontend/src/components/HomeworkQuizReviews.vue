<template>
	<div class="ms-8 flex flex-wrap gap-2 py-1">
		<router-link
			v-for="review in reviews"
			:key="review.submission"
			:to="{
				name: 'QuizSubmission',
				params: { submission: review.submission },
				query: { hw: assignment },
			}"
			class="rounded-4 px-2 py-1 text-sm font-medium underline"
			:class="review.pending ? 'bg-surface-blue-1 text-ink-blue-6' : 'text-ink-gray-6'"
		>
			{{ review.pending ? __('Review attempt {0}').format(review.number)
				: __('View attempt {0}').format(review.number) }}
			<span v-if="review.ai_state === 'manual'"> · Работа сдана, требуется проверка учителем</span>
			<span v-else-if="review.ai_state === 'pending'"> · Тест проверяется</span>
			<span v-if="!review.pending"> · {{ review.score }} / {{ review.maximum }}</span>
		</router-link>
	</div>
</template>

<script setup>
defineProps({
	reviews: { type: Array, required: true },
	assignment: { type: String, required: true },
})
</script>
