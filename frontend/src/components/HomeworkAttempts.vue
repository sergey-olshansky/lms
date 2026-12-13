<template>
	<section v-if="items.length" class="space-y-3">
		<h3 class="text-lg font-semibold">{{ __('Student tests') }}</h3>
		<div
			v-for="test in items"
			:key="test.quiz"
			class="space-y-3 rounded-7 border border-outline-gray-2 p-4"
		>
			<div class="flex flex-wrap items-center justify-between gap-2">
				<strong class="text-base">{{ test.title }}</strong>
				<span class="text-sm text-ink-gray-6">
					{{
						test.limit
							? __('Attempts left for the student: {0}').format(
									String(Math.max(0, test.limit - test.attempts.length))
								)
							: __('Unlimited attempts')
					}}
				</span>
			</div>
			<div v-if="!draftsOnly" class="flex flex-wrap gap-2">
				<router-link
					v-for="a in test.attempts"
					:key="a.name"
					:to="{
						name: 'QuizSubmission',
						params: { submission: a.name },
						query: { hw: assignment },
					}"
					class="rounded-6 border border-outline-gray-2 px-3 py-2 text-sm hover:underline"
					:class="{ 'best-result': a.best }"
				>
					{{ __('Attempt {0}').format(String(a.attempt_number)) }} ·
					{{ a.pending ? (a.score ? a.score + ' / ' + a.score_out_of : 'Без итоговой оценки') : a.percentage + '%' }}
					<b v-if="a.ai_manual" class="block text-ink-orange-6">Сдано · ожидает проверки</b>
					<span v-else-if="a.pending" class="block">{{ a.ai_pending ? 'Тест проверяется' : __('Awaiting grading') }}</span>
					<b v-if="a.best" class="block text-xs">{{ __('Best attempt') }}</b>
				</router-link>
				<span
					v-if="!test.attempts.length && !test.draft.length"
					class="text-sm text-ink-gray-5"
					>{{ __('Not started') }}</span
				>
			</div>
			<details
				v-if="test.draft.length"
				class="rounded-6 bg-surface-orange-1 p-3 text-sm"
			>
				<summary class="cursor-pointer font-medium">
					{{
						__('Draft · {0} of {1} answered').format(
							String(test.draft.filter((r) => r.answer).length),
							String(test.draft.length)
						)
					}}
					· {{ test.updated.slice(0, 16) }}
				</summary>
				<p class="my-3">
					{{
						__(
							'The student has not submitted this attempt. It does not count towards the score.'
						)
					}}
				</p>
				<ol class="space-y-2">
					<li
						v-for="(row, i) in test.draft"
						:key="i"
						class="space-y-2 break-words rounded-5 bg-surface-base p-3"
					>
						<b
							>№ {{ i + 1 }}
							{{ row.current ? ' · ' + __('Stopped here') : '' }}</b
						>
						<div v-safe-html:rich="row.text || ''"></div>
						<div
							v-if="row.answer"
							class="whitespace-pre-line text-ink-gray-8"
							v-safe-html:rich="row.answer"
						></div>
						<span v-else class="text-ink-gray-5">{{ __('No answer') }}</span>
					</li>
				</ol>
			</details>
		</div>
	</section>
</template>
<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { call } from 'frappe-ui'
const props = defineProps({
	assignment: { type: String, required: true },
	live: Boolean,
	draftsOnly: Boolean,
})
const items = ref([])
let busy = false
let timer
async function refresh() {
	if (busy || document.hidden) return
	busy = true
	try {
		const rows = await call('lms.lms.quiz_history.homework_attempts', {
			assignment: props.assignment,
		})
		items.value = props.draftsOnly ? rows.filter(row => row.draft.length) : rows
	} catch {
		items.value = []
	} finally {
		busy = false
	}
}
defineExpose({ refresh })
onMounted(() => {
	refresh()
	if (props.live) timer = setInterval(refresh, 15000)
	document.addEventListener('visibilitychange', refresh)
})
onUnmounted(() => {
	clearInterval(timer)
	document.removeEventListener('visibilitychange', refresh)
})
</script>
<style scoped>
.best-result {
	background: var(--surface-green-2);
	color: var(--ink-green-7);
	border-color: var(--outline-green-3);
}
</style>
