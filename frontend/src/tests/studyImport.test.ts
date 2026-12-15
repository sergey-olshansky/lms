import { ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import StudyImport from '@/components/Study/StudyImport.vue'

const state = vi.hoisted(() => ({ call: vi.fn(), upload: vi.fn() }))
vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot/></button>' },
	FileUploadHandler: class {
		upload = state.upload
	},
	call: state.call,
	toast: {},
}))

const students = [
	{ name: 'first', full_name: 'Лена Смирнова' },
	{ name: 'second', full_name: 'Ира К.' },
	{ name: 'third', full_name: 'Ира К.' },
]
const work = () => ({
	student: 'Лена Смирнова',
	title: 'Вариант',
	date: '2026-12-01',
	cells: [
		{ n: 1, marks: 1, maximum: 1 },
		{ n: 3, marks: 0, maximum: 2 },
	],
	score: 1 as number | null,
	maximum: 3,
	warning: 'Проверьте задание № 3',
})
function ready(works = [work()]) {
	return {
		status: 'ready',
		today: '2026-12-15',
		students,
		works,
		groups: [{ name: 'g', title: 'Практика' }],
	}
}
function open(holdPageLayout = ref(false)) {
	return mount(StudyImport, {
		props: { member: 'first', initialGroup: 'g' },
		global: { provide: { holdPageLayout } },
	})
}
async function choose(w: ReturnType<typeof open>, name = 'оценки.xlsx') {
	const input = w.get('input[type=file]')
	Object.defineProperty(input.element, 'files', {
		configurable: true,
		value: [new File(['test'], name)],
	})
	await input.trigger('change')
}
const submit = (w: ReturnType<typeof open>) => w.get('footer button:last-child')
async function start(w: ReturnType<typeof open>) {
	await choose(w)
	await submit(w).trigger('click')
	await flushPromises()
}

describe('Teacher review of imported results', () => {
	beforeEach(() => {
		vi.stubGlobal('__', (text: string) => text)
		HTMLDialogElement.prototype.showModal = vi.fn()
		state.upload.mockReset().mockResolvedValue({ token: 'ticket' })
		state.call.mockReset()
	})
	afterEach(() => {
		vi.useRealTimers()
		vi.unstubAllGlobals()
	})
	it('waits for confirmation, preserves zero and posts only the selected, corrected work', async () => {
		vi.useFakeTimers()
		state.call
			.mockResolvedValueOnce({ status: 'pending' })
			.mockResolvedValueOnce(ready([work(), { ...work(), student: 'Ира К.' }]))
			.mockResolvedValueOnce({ imported: 1 })
		const w = open()
		await start(w)
		expect(state.upload).toHaveBeenCalledWith(
			expect.any(File),
			expect.objectContaining({
				upload_endpoint: '/api/method/lms.lms.study_import.upload',
			})
		)
		expect(w.text()).toContain('GLM разбирает')
		await vi.advanceTimersByTimeAsync(2100)
		await flushPromises()
		expect(state.call).toHaveBeenCalledTimes(2)
		const rows = w.findAll('article')
		expect((rows[0].get('select').element as HTMLSelectElement).value).toBe(
			'first'
		)
		expect((rows[1].get('select').element as HTMLSelectElement).value).toBe('')
		expect(submit(w).attributes('disabled')).toBeDefined()
		await rows[1].get('[aria-label="Исключить работу 2"]').trigger('click')
		expect(rows[0].text()).toContain('Проверьте задание')
		const marks = rows[0].findAll('input[aria-label="Баллы"]')[1]
		expect((marks.element as HTMLInputElement).value).toBe('0')
		await marks.setValue(3)
		expect(submit(w).attributes('disabled')).toBeDefined()
		await marks.setValue(1.5)
		expect(rows[0].text()).toContain('2.5 / 3')
		expect(rows[0].text()).toContain('В документе итог')
		await rows[0].get('input[maxlength]').setValue('Вариант 2')
		await submit(w).trigger('click')
		await flushPromises()
		expect(state.call).toHaveBeenLastCalledWith(
			'lms.lms.study_import.confirm',
			{
				token: 'ticket',
				group: 'g',
				works: [
					{
						member: 'first',
						title: 'Вариант 2',
						date: '2026-12-01',
						cells: [
							{ n: 1, marks: 1, maximum: 1 },
							{ n: 3, marks: 1.5, maximum: 2 },
						],
					},
				],
			}
		)
		expect(w.emitted('imported')).toEqual([[1]])
		w.unmount()
	})
	it('handles a total without inventing question numbers, and keeps edits on rejection', async () => {
		state.call
			.mockResolvedValueOnce(
				ready([{ ...work(), student: '', cells: [], date: '', score: null }])
			)
			.mockRejectedValueOnce({ messages: ['Повтор'] })
		const w = open()
		await start(w)
		expect(w.text()).toContain('Только итог')
		expect(submit(w).attributes('disabled')).toBeDefined()
		await w.get('input[type=date]').setValue('2026-12-14')
		await w.get('input[type=number]').setValue(0)
		await submit(w).trigger('click')
		await flushPromises()
		expect(state.call.mock.lastCall?.[1].works[0]).toMatchObject({
			member: 'first',
			cells: [],
			score: 0,
			maximum: 3,
		})
		expect(w.get('[role=alert]').text()).toContain('Повтор')
		expect(w.emitted('imported')).toBeUndefined()
		expect(
			(w.get('input[type=number]').element as HTMLInputElement).value
		).toBe('0')
		w.unmount()
	})
	it('rejects unsupported files locally and stops polling after cancellation', async () => {
		vi.useFakeTimers()
		state.call.mockResolvedValue({ status: 'pending' })
		const hold = ref(false)
		const w = open(hold)
		expect(hold.value).toBe(true)
		await choose(w, 'other.exe')
		expect(w.get('[role=alert]').text()).toContain('формат')
		expect(state.upload).not.toHaveBeenCalled()
		await start(w)
		await w.get('footer button').trigger('click')
		expect(w.emitted('close')).toHaveLength(1)
		w.unmount()
		expect(hold.value).toBe(false)
		await vi.advanceTimersByTimeAsync(6000)
		expect(state.call).toHaveBeenCalledTimes(1)
	})
})
