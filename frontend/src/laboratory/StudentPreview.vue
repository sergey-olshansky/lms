<template>
	<p class="meta">Можно попробовать ответить. Ответы не сохраняются.</p>
	<template v-for="(item, i) in items" :key="i">
		<QuizPaperItem
			v-if="item.controls"
			:question="item"
			:previous-prompt="items[i - 1]?.html"
			:details="{ ...item.controls, question: item.html }"
			:number="sample || trainer ? i + 1 : Number(item.label)"
			:total="sample || trainer ? items.length : maximum"
			:group="'preview-' + i"
			:answer="answers[i] || []"
			:verdict="[]"
			:correct="false"
			:busy="false"
			:can-check="false"
			:flagged="!!flags[i]"
			@flag="flags[i] = $event"
			@type="answers[i] = $event"
			@pick="pick(i, $event)"
		>
			<template #source>
				<QuestionSource :source="item.source_link" />
			</template>
		</QuizPaperItem>
		<Questions
			v-else
			:items="[trainer ? { ...item, label: String(i + 1) } : item]"
		/>
	</template>
</template>
<script setup>
import QuestionSource from '@/laboratory/QuestionSource.vue'
import { computed, ref } from 'vue'
import QuizPaperItem from '@/components/Assessment/QuizPaperItem.vue'
import { pickPaperOption } from '@/utils/quizPaper'
import Questions from './Questions.vue'

const props = defineProps({
	rows: Array,
	sample: Boolean,
	trainer: Boolean,
	maximum: { type: Number, default: 34 },
})
const items = computed(() => props.rows.flatMap((row) => row.items))
const answers = ref({})
const flags = ref({})
function pick(i, index) {
	const next = pickPaperOption(
		items.value[i].controls,
		answers.value[i] || [],
		index,
	)
	if (next) answers.value[i] = next
}
</script>
