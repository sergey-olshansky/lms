<template>
	<div v-if="common" class="question common" v-safe-html:rich="common" />
	<div v-for="item in items" :key="item.label">
		<strong>№ {{ item.label }}</strong>
		<span v-if="item.mode" class="mode">{{ modes[item.mode] }}</span>
		<div class="question" v-safe-html:rich="item.html.slice(common.length)" />
	</div>
</template>
<script setup>
import { computed } from 'vue'
import { sharedInstruction } from '@/utils/quizPaper'
const modes = {
	choices: 'Выбор вариантов · автопроверка',
	input: 'Краткий ответ · автопроверка',
	written: 'Решение от руки · приложить файл',
	pending: 'Краткий ответ · проверим ключ при сохранении',
}
const props = defineProps({ items: Array })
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
.question :deep(td) {
	padding: 4px;
	vertical-align: top;
}
.question :deep(p) {
	margin: 6px 0;
}
</style>
