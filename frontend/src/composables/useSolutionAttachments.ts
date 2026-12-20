import { computed, ref, shallowRef, watch } from 'vue'
import { toast } from 'frappe-ui'
import { resourceErrorMessage } from '@/utils/resource'

type Quota = { used?: number; quota?: number; remaining?: number }
export type SolutionBundle<Row> = Quota & {
	rows: Row[]
	can_upload?: boolean
	quiz_files?: unknown[]
}

function available({ used, quota }: Quota) {
	if (typeof used !== 'number' || typeof quota !== 'number' ||
		!Number.isSafeInteger(used) || !Number.isSafeInteger(quota) || used < 0 || quota <= 0) return null
	return Math.max(0, quota - used)
}

export function quotaSize(bytes?: number) {
	if (!bytes) return '0 МБ'
	if (bytes < 1024) return bytes + ' Б'
	if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + ' КБ'
	return Number((bytes / (1024 * 1024)).toFixed(2)).toLocaleString('ru-RU') + ' МБ'
}

// A draft quiz and a homework solution are distinct bundles with the same
// byte accounting. Keep the last good listing visible across network failures.
export function useSolutionAttachments<Row>(
	scope: () => string,
	list: () => Promise<SolutionBundle<Row>>,
	onState: (data: SolutionBundle<Row>) => void,
	onBusy: (busy: boolean) => void,
) {
	const state = shallowRef<SolutionBundle<Row>>({ rows: [] })
	const loading = ref(true)
	const unavailable = ref(false)
	const busy = ref(false)
	const remaining = computed(() => unavailable.value ? null : available(state.value))
	const mbQuota = computed(() => String(Math.round((state.value.quota || 0) / (1024 * 1024))))
	let generation = 0

	const setBusy = (value: boolean) => {
		if (busy.value === value) return
		busy.value = value
		onBusy(value)
	}

	async function reload() {
		const run = ++generation
		try {
			const data = await list()
			if (run !== generation) return
			if (!Array.isArray(data?.rows)) throw new Error('Не удалось получить список файлов.')
			unavailable.value = false
			state.value = data
			onState(data)
		} catch (error) {
			if (run !== generation) return
			unavailable.value = true
			toast.error(resourceErrorMessage(error, 'Не удалось получить список файлов.'))
		} finally {
			if (run === generation) loading.value = false
		}
	}

	watch(scope, (key) => {
		generation++
		setBusy(false)
		state.value = { rows: [] }
		unavailable.value = false
		loading.value = Boolean(key)
		if (key) reload()
	}, { immediate: true })

	async function refresh(action?: () => Promise<void>) {
		if (busy.value) return
		const key = scope()
		setBusy(true)
		try {
			if (action) await action()
			if (key === scope()) await reload()
		} catch (error) {
			toast.error(resourceErrorMessage(error, __('Error')))
		} finally {
			if (key === scope()) setBusy(false)
		}
	}

	// Do not release the finish/hand-in buttons between the last upload
	// and the refreshed file count used by the submission dialog.
	async function uploading(active: boolean) {
		const key = scope()
		if (!active) await reload()
		if (key === scope()) setBusy(active)
	}

	async function validateUpload(file: File) {
		// Missing or inconsistent "remaining" is not a full disk. Fetch a
		// fresh snapshot, then reconstruct the balance from its byte totals.
		if (remaining.value == null || state.value.remaining !== remaining.value) await reload()
		const bytes = remaining.value
		if (bytes == null) return 'Не удалось уточнить свободное место. Нажмите «Пересчитать».'
		if (file.size > bytes) return 'Недостаточно места. Доступно ' + quotaSize(bytes) + '.'
		return null
	}

	function registerFile(response: { state?: Quota }) {
		const { quota, used, remaining } = response.state || {}
		// Never carry the previous balance to the next file after a partial response.
		state.value = { ...state.value, quota, used, remaining }
	}

	return { state, busy, loading, unavailable, remaining, mbQuota, reload, refresh, uploading, validateUpload, registerFile }
}
