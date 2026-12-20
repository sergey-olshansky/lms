import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import QuizFiles from '@/components/Assessment/QuizFileAttachments.vue'
import HomeworkFiles from '@/components/HomeworkSolutionFiles.vue'
import HomeworkContextBanner from '@/components/HomeworkContextBanner.vue'

const transport = vi.hoisted(() => ({ call: vi.fn(), upload: vi.fn() }))
vi.mock('frappe-ui', () => ({
	toast: { error: vi.fn(), success: vi.fn() },
	Button: { template: '<button type="button"><slot /></button>' },
	call: transport.call,
	createResource: ({ url, makeParams }: { url: string; makeParams: () => object }) => ({ submit: () => transport.call(url, makeParams()) }),
	FileUploadHandler: class {
		on() {}
		upload(file: File, options: object) { return transport.upload(file, options) }
	},
}))

const quota = 100 * 1024 * 1024
let files: { name: string; file_size: number; file_name: string; file_url?: string; can_delete: boolean }[] = []
function snapshot() {
	const used = files.reduce((total, row) => total + row.file_size, 0)
	return { used, quota, remaining: quota - used, rows: files.slice(), can_upload: true }
}

beforeEach(() => {
	files = []
	transport.call.mockReset().mockImplementation(async (method: string, args: { attachment: string }) => {
		if (method.includes('.delete_')) files = files.filter(row => row.name !== args.attachment)
		return snapshot()
	})
	transport.upload.mockReset().mockImplementation(async (file: File) => {
		files.push({ name: file.name, file_size: file.size, file_name: file.name, can_delete: true })
		const { quota, used, remaining } = snapshot()
		return { name: file.name, file_name: file.name, state: { quota, used, remaining } }
	})
})

async function render(quiz: boolean) {
	const global = { mocks: { __: window.__ }, stubs: { HomeworkPhotos: true } }
	const panel = quiz
		? mount(QuizFiles, { props: { editable: true, quiz: 'Q' }, global })
		: mount(HomeworkFiles, { props: { detail: { data: { name: 'HW' } } }, global })
	await flushPromises()
	return panel
}

async function pick(panel: Awaited<ReturnType<typeof render>>, ...sizes: number[]) {
	const input = panel.get('input[type=file]')
	Object.defineProperty(input.element, 'files', {
		configurable: true,
		value: sizes.map(size => new File([new Uint8Array(size * 1024)], size + '.jpg', { type: 'image/jpeg' })),
	})
	await input.trigger('change')
	await flushPromises()
}

describe.each([true, false])('solution bundles (quiz=%s)', quiz => {
	it.each([undefined, 0])('recovers a 70 + 68 KB batch from an inconsistent remaining=%s', async remaining => {
		const initial = { ...snapshot(), remaining }
		transport.call.mockResolvedValueOnce(initial).mockResolvedValueOnce(initial)
		const panel = await render(quiz)
		await pick(panel, 70, 68)
		expect(transport.call).toHaveBeenCalledTimes(3)
		expect(transport.upload.mock.calls.map(([file]) => file.name)).toEqual(['70.jpg', '68.jpg'])
		expect(panel.text()).toContain('Занято 138 КБ')
		await pick(panel, 1, 2, 3)
		expect(files).toHaveLength(5)
		panel.unmount()
		const restored = await render(quiz)
		for (const file of files) expect(restored.text()).toContain(file.file_name)
		const remove = quiz ? 'quiz-file-remove-' : 'solution-remove-'
		await restored.get('[data-testid="' + remove + '70.jpg"]').trigger('click')
		await flushPromises()
		expect(restored.text()).not.toContain('70.jpg')
		expect(restored.text()).toContain('Занято 74 КБ')
		restored.unmount()
	})

	it('waits for the reconciled list before releasing submission', async () => {
		const panel = await render(quiz)
		let finish!: (data: ReturnType<typeof snapshot>) => void
		transport.call.mockImplementationOnce(() => new Promise(resolve => { finish = resolve }))
		await pick(panel, 1)
		const event = quiz ? 'busy' : 'uploading'
		expect(panel.emitted(event)).toEqual([[true]])
		expect(panel.get('[data-testid="recalculate-quota"]').attributes('disabled')).toBeDefined()
		finish(snapshot())
		await flushPromises()
		expect(panel.emitted(event)).toEqual([[true], [false]])
		panel.unmount()
	})

	it('preserves uploaded files after a network error, then retries only the unfinished files', async () => {
		const panel = await render(quiz)
		await pick(panel, 1)
		transport.upload.mockRejectedValueOnce({ status: 0, message: 'Maximum size' })
		transport.call.mockRejectedValueOnce(new Error('Offline'))
		await pick(panel, 2, 3)
		expect(panel.text()).toContain('Связь прервалась')
		expect(panel.text()).toContain('1.jpg')
		expect(panel.text()).not.toContain('Maximum size')
		await panel.get('[data-testid="retry-batch"]').trigger('click')
		await flushPromises()
		expect(transport.upload.mock.calls.map(([file]) => file.name)).toEqual(['1.jpg', '2.jpg', '2.jpg', '3.jpg'])
		expect(panel.text()).toContain('Занято 6 КБ')
		panel.unmount()
	})

	it('recalculates after another tab deletes files and retries a blocked file independently', async () => {
		files = [{ name: 'full', file_name: 'full.pdf', file_size: quota, can_delete: true }]
		const panel = await render(quiz)
		await pick(panel, 1, 2)
		expect(transport.upload).not.toHaveBeenCalled()
		expect(panel.text()).toContain('Недостаточно места')
		files = []
		await panel.get('[data-testid="recalculate-quota"]').trigger('click')
		await flushPromises()
		expect(panel.text()).toContain('Свободно 100 МБ')
		await panel.get('[data-testid="retry-file-1"]').trigger('click')
		await flushPromises()
		expect(files.map(row => row.file_name)).toEqual(['2.jpg'])
		expect(panel.find('[data-testid="retry-file-0"]').exists()).toBe(true)
		panel.unmount()
	})
})

it('renders all five bound quiz files for the teacher without an editable uploader', async () => {
	files = [1, 2, 3, 4, 5].map(n => ({
		name: 'attachment-' + n, file_name: n + '.jpg', file_size: n * 1024, can_delete: false,
		file_url: '/private/files/' + n + '.jpg',
	}))
	const panel = mount(QuizFiles, {
		props: { submission: 'SUB-1', canArchive: true },
		global: { mocks: { __: window.__ }, stubs: { HomeworkPhotos: true } },
	})
	await flushPromises()
	expect(transport.call.mock.calls).toEqual([
		['lms.lms.quiz_submission_attachments.get_submission_attachments', { submission: 'SUB-1' }],
	])
	expect(panel.findAll('a[download]')).toHaveLength(5)
	expect(panel.find('input[type=file]').exists()).toBe(false)
	expect(panel.find('[data-testid="recalculate-quota"]').exists()).toBe(false)
	expect(panel.find('[data-testid="quiz-files-zip"]').exists()).toBe(true)
	panel.unmount()
})

describe('homework handoff on the quiz result', () => {
	it.each([
		['In Progress', 5, true], ['In Progress', 6, true], ['Review', 6, false], ['Done', 6, false],
	])('links to the correct card for %s with %s credits, never auto-submits', async (status, completed, canSubmit) => {
		transport.call.mockResolvedValue({
			viewer_is_student: true, name: 'HW-1', status,
			completed_requirements: completed, total_requirements: 6,
		})
		const panel = mount(HomeworkContextBanner, {
			props: { assignmentId: 'HW-1', result: true },
			global: { mocks: { __: window.__ } },
		})
		await flushPromises()
		expect(panel.get('[data-testid="quiz-return-homework"]').attributes('href')).toBe('/lms/homework/assignment/HW-1')
		expect(panel.text().includes('Перейти к сдаче ДЗ')).toBe(canSubmit)
		expect(transport.call.mock.calls).toEqual([['lms.lms.homework_api.get_homework_assignment', { name: 'HW-1' }]])
		panel.unmount()
	})
})
