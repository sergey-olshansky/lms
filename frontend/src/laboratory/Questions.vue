<template>
	<div v-for="item in items" :key="item.label">
		<strong>№ {{ item.label }}</strong>
		<div class="question" v-safe-html:rich="item.html" />
	</div>
</template>
<script setup>
defineProps({ items: Array })
</script>
<style scoped>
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
