<template>
	<div v-for="item in items" :key="item.label">
		<strong>№ {{ item.label }}</strong>
		<span v-if="item.mode" class="mode">{{ modes[item.mode] }}</span>
		<div class="question" v-safe-html:rich="item.html" />
	</div>
</template>
<script setup>
const modes = {
	choices: 'Выбор вариантов · автопроверка',
	input: 'Краткий ответ · автопроверка',
	written: 'Решение от руки · приложить файл',
	pending: 'Краткий ответ · проверим ключ при сохранении',
}
defineProps({ items: Array })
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
		17px/1.5 Georgia,
		serif;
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
