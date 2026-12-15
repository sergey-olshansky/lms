<template>
	<span class="badge" :class="method"
		><span :class="icon" class="size-4 shrink-0" />{{ labels[method] }}</span
	>
</template>
<script setup>
import { computed } from 'vue'
const props = defineProps({ method: { type: String, required: true } })
const labels = {
	imported: 'Из документа',
	teacher: 'Проверено учителем',
	auto: 'Проверено автоматически',
	pending: 'Ожидает проверки',
}
const icon = computed(
	() =>
		({
			imported: 'lucide-file-up',
			teacher: 'lucide-user-check',
			auto: 'lucide-check-check',
			pending: 'lucide-clock',
		}[props.method])
)
</script>
