<template>
	<dialog
		ref="box"
		class="study dialog"
		:aria-labelledby="titleId"
		@cancel.prevent="$emit('close')"
	>
		<header class="between">
			<h2 :id="titleId">{{ title }}</h2>
			<button
				class="tool"
				aria-label="Закрыть"
				type="button"
				@click="$emit('close')"
			>
				<span class="lucide-x size-5" />
			</button>
		</header>
		<slot />
	</dialog>
</template>
<script setup>
import { onMounted, ref, provide, useId } from 'vue'
defineProps({ title: String })
defineEmits(['close'])
const titleId = useId()
const box = ref()
// Native modal dialogs make portals mounted on the document body inert.
provide(Symbol.for('frappe-ui:portal-target'), box)
onMounted(() => box.value.showModal())
</script>
