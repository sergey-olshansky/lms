<template>
	<div v-if="common" class="question common" v-safe-html:rich="common" />
	<div v-for="item in items" :key="item.label">
		<strong>№ {{ item.label }}</strong>
		<QuestionSource :source="item.source_link" />
		<span v-if="item.mode" class="mode">{{ modes[item.mode] }}</span>
		<button
			v-if="item.html.startsWith('<img')"
			type="button"
			class="zoom"
			:aria-pressed="expanded === item.label"
			@click="expanded = expanded === item.label ? '' : item.label"
		>
			{{ expanded === item.label ? 'По ширине' : 'Увеличить' }}
		</button>
		<div
			class="question"
			:class="{ expanded: expanded === item.label }"
			v-safe-html:rich="item.html.slice(common.length)"
		/>
	</div>
</template>
<script setup>
import QuestionSource from '@/laboratory/QuestionSource.vue'
import { computed, ref } from 'vue'
import { sharedInstruction } from '@/utils/quizPaper'
const modes = {
	choices: 'Выбор вариантов · автопроверка',
	input: 'Краткий ответ · автопроверка',
	written: 'Решение от руки · приложить файл',
	pending: 'Краткий ответ · вручную, ключ не подтверждён',
}
const props = defineProps({ items: Array })
const expanded = ref('')
const common = computed(() =>
	sharedInstruction(props.items.map((item) => item.html))
)
</script>
<style scoped>
.mode {
	margin-left: 8px;
	color: var(--ink-gray-6);
	font-size: 13px;
}
.question {
	overflow: auto;
	font:
		16px/1.5 Georgia,
		serif;
}
.common {
	padding: 8px 14px;
	background: var(--surface-gray-1);
	border-radius: 10px;
}
.question :deep(img) {
	display: inline-block;
	max-width: 100%;
	height: auto;
}
.zoom {
	margin-left: 8px;
	padding: 6px;
	font-size: 14px;
	text-decoration: underline;
}
.question.expanded :deep(img) {
	max-width: none;
	width: max(100%, 880px);
}
.question :deep(td) {
	padding: 4px;
	vertical-align: top;
}
.question :deep(p) {
	margin: 6px 0;
}
</style>
