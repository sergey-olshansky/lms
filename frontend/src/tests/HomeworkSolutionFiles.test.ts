import { reactive } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { routes } from '@/routes'
import { copyText } from '@/utils/clipboard'
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

// Card #45 + R04/R05 (round 6) + hotfix 2026-10-25: the solution-files panel
// against the REAL batch uploader component -- the queue posts the picked
// files sequentially, ONE request per file (per-file atomicity), the
// client gate blocks a file that cannot fit the cumulative remaining quota
// BEFORE the network, a failed file reports its cause and stops the queue
// while the files that fit stay, and the one-request registration contract
// holds: no follow-up attach_file call (the prod incident was exactly that
// lost hand-off). The teacher scope additionally renders the photo gallery
// and the one-zip archive link.
const state = vi.hoisted(() => ({
	upload: vi.fn(),
	calls: { methods: [] as string[] },
	listPayload: null,
	viewerCanTeach: false,
	cancelled: false,
	card: {} as Record<string, unknown>,
}))

vi.mock('@/utils/clipboard', () => ({ copyText: vi.fn() }))

// The frappe-ui transport (FileUploadHandler is exported from the package
// root): mocked at the module name -- no absolute paths, so the suite runs
// on any checkout.
vi.mock('frappe-ui', () => {
	class FakeHandler {
		listeners: Record<string, Function[]> = {}
		on(event: string, handler: Function) {
			;(this.listeners[event] ||= []).push(handler)
		}
		trigger(event: string, data?: unknown) {
			;(this.listeners[event] || []).forEach((handler) => handler(data))
		}
		upload(file: File, options: unknown) {
			this.trigger('start')
			this.trigger('progress', { uploaded: (file.size || 1) / 2, total: file.size || 1 })
			return state.upload(file, options)
		}
	}
	return {
		FileUploadHandler: FakeHandler,
		usePageMeta: vi.fn(),
		Dropdown: true,
		FormControl: true,
		createResource: ({ makeParams }) => reactive({
			data: null,
			async reload() {
				this.data = {
					name: makeParams().name,
					viewer_is_student: !state.viewerCanTeach,
					viewer_can_teach: state.viewerCanTeach,
					cancelled: state.cancelled,
					status: 'In Progress',
					requirements: [],
					history: [],
					...state.card,
				}
				return this.data
			},
		}),
		Dialog: { template: '<div><slot /></div>' },
		Button: { template: '<button type="button"><slot /></button>' },
		toast: { success: vi.fn(), error: vi.fn() },
		call: (method: string) => {
			state.calls.methods.push(method)
			return method.endsWith('list_attachments')
				? Promise.resolve(state.listPayload)
				: Promise.resolve({})
		},
	}
})

if (!('format' in String.prototype)) {
	Object.defineProperty(String.prototype, 'format', {
		value(this: string, ...args: unknown[]) {
			return this.replace(
				/\{(\d+)\}/g,
				(_: string, i: string) =>
					// @ts-expect-error index access on unknown
					args[Number(i)] ?? ''
			)
		},
	})
}

import Panel from '@/components/HomeworkSolutionFiles.vue'

const studentPayload = () => ({
	rows: [
		{
			name: 'row-1',
			file: 'file-1',
			file_name: 'solution.pdf',
			file_size: 10,
			uploaded_at: '2026-10-22 10:00:00',
			uploaded_by_name: 'Student',
			uploaded_by: 'student@example.com',
			file_url: '/private/files/solution.pdf',
			download_url: '/private/files/solution.pdf?download=1',
			can_delete: true,
		},
	],
	used: 100 * 1024 * 1024 - 100,
	remaining: 100,
	quota: 100 * 1024 * 1024,
	can_upload: true,
})

const teacherPayload = () => ({
	rows: [
		{
			name: 'row-1',
			file: 'file-1',
			file_name: 'page-1.png',
			file_size: 2048,
			uploaded_at: '2026-11-11 10:00:00',
			uploaded_by_name: 'Student',
			uploaded_by: 'student@example.com',
			file_url: '/private/files/page-1.png',
			download_url: '/private/files/page-1.png?download=1',
			can_delete: false,
		},
		{
			name: 'row-2',
			file: 'file-2',
			file_name: 'notes.txt',
			file_size: 32,
			uploaded_at: '2026-11-11 10:01:00',
			uploaded_by_name: 'Student',
			uploaded_by: 'student@example.com',
			file_url: '/private/files/notes.txt',
			download_url: '/private/files/notes.txt?download=1',
			can_delete: false,
		},
	],
	used: 2080,
	remaining: 0,
	quota: 100 * 1024 * 1024,
	can_upload: false,
})

beforeEach(() => {
	state.upload.mockReset()
	state.upload.mockImplementation(async (file: File) => ({
		name: 'row-9',
		file_name: file.name,
		state: { used: 20, quota: 100 * 1024 * 1024, remaining: 100 * 1024 * 1024 - 20 },
	}))
	state.calls.methods.length = 0
	state.viewerCanTeach = false
	state.card = {}
	state.cancelled = false
	state.listPayload = studentPayload()
})

const render = async (viewerCanTeach = false) => {
	const wrapper = mount(Panel, {
		props: {
			detail: { data: { name: 'hw-1', viewer_can_teach: viewerCanTeach } },
		},
		global: { mocks: { __: (s: string) => s } },
	})
	await flushPromises()
	return wrapper
}

const pick = async (wrapper: ReturnType<typeof mount>, files: [string, number][]) => {
	const input = wrapper.find('input[type=file]')
	expect(input.exists()).toBe(true)
	Object.defineProperty(input.element, 'files', {
		value: files.map(
			([name, size]) => new File(['x'.repeat(size)], name, { type: 'text/plain' })
		),
		configurable: true,
	})
	await input.trigger('change')
	await flushPromises()
}

const queueStatus = (wrapper: ReturnType<typeof mount>) =>
	wrapper.findAll('[data-testid^="batch-status-"]').map((node) => node.text())

describe('HomeworkSolutionFiles (card #45 batch + archive)', () => {
	it('uploads a file that fits the remaining quota', async () => {
		const wrapper = await render()
		await pick(wrapper, [['solution.txt', 10]])
		expect(state.upload).toHaveBeenCalledOnce()
		expect(wrapper.emitted('uploading')).toEqual([[true], [false]])
		wrapper.unmount()
	})

	it('uploads a picked batch sequentially, one request per file', async () => {
		const wrapper = await render()
		await pick(wrapper, [
			['photo-1.png', 10],
			['photo-2.png', 20],
			['photo-3.png', 30],
		])
		expect(state.upload).toHaveBeenCalledTimes(3)
		expect(state.upload.mock.calls.map(([file]) => file.name)).toEqual([
			'photo-1.png',
			'photo-2.png',
			'photo-3.png',
		])
		expect(queueStatus(wrapper)).toEqual([]) // Successful uploads appear in the server file list.
		expect(wrapper.emitted('uploading')).toEqual([[true], [false]])
		wrapper.unmount()
	})

	it('blocks a file that exceeds the remaining quota before the network', async () => {
		const wrapper = await render()
		// listPayload.remaining = 100 bytes.
		await pick(wrapper, [['big.bin', 101]])
		expect(state.upload).not.toHaveBeenCalled()
		wrapper.unmount()
	})

	it('stops the queue at a failed file and keeps the files that fit', async () => {
		const wrapper = await render()
		state.upload.mockImplementation(async (file: File) => {
			if (file.name === 'photo-2.png') {
				throw new Error(
					'The solution files together cannot exceed 100 MB. Used: 98.0 MB, remaining: 2.0 MB.'
				)
			}
			return {
				name: 'row-9',
				file_name: file.name,
				state: { used: 20, quota: 100 * 1024 * 1024, remaining: 100 * 1024 * 1024 - 20 },
			}
		})
		await pick(wrapper, [
			['photo-1.png', 10],
			['photo-2.png', 20],
			['photo-3.png', 30],
		])
		// The overflowing file reported its cause and the queue stopped: the
		// third file never travelled, the first one stayed attached.
		expect(state.upload).toHaveBeenCalledTimes(2)
		const statuses = queueStatus(wrapper)
		expect(statuses).toEqual(['Upload failed', 'Not uploaded'])
		const error = wrapper.find('[data-testid^="batch-error-"]').text()
		expect(error).toContain('cannot exceed 100 MB')
		// The batch end reconciles from the server.
		expect(state.calls.methods).toContain('lms.lms.homework_attachments.list_attachments')
		expect(wrapper.emitted('uploading')).toEqual([[true], [false]])
		wrapper.unmount()
	})

	it('renders a download action with the forced-download URL for an existing solution', async () => {
		const wrapper = await render()
		const link = wrapper.find('[data-testid="solution-download-row-1"]')
		expect(link.exists()).toBe(true)
		expect(link.attributes('href')).toBe('/private/files/solution.pdf?download=1')
		wrapper.unmount()
	})

	it('registers in the upload request itself -- no follow-up attach_file call', async () => {
		const wrapper = await render()
		state.calls.methods.length = 0
		await pick(wrapper, [
			['photo-1.png', 10],
			['photo-2.png', 20],
		])
		expect(state.upload).toHaveBeenCalledTimes(2)
		expect(state.calls.methods).not.toContain(
			'lms.lms.homework_attachments.attach_file'
		)
		wrapper.unmount()
	})

	it('survives a payload it cannot parse and still reconciles from the server', async () => {
		const wrapper = await render()
		state.upload.mockImplementationOnce(async () => null)
		await pick(wrapper, [['solution.txt', 10]])
		expect(state.upload).toHaveBeenCalledOnce()
		expect(wrapper.emitted('uploading')).toEqual([[true], [false]])
		expect(state.calls.methods).toContain(
			'lms.lms.homework_attachments.list_attachments'
		)
		wrapper.unmount()
	})
})

describe('HomeworkSolutionFiles quiz bundles (#1904-B)', () => {
	const bundlePayload = () => ({
		...state.listPayload,
		quiz_files: [
			{
				quiz: 'QUIZ-9',
				quiz_title: 'Written solutions test',
				submission: 'SUBM-9',
				rows: [
					{
						name: 'att-9',
						file_name: 'solution.png',
						file_size: 2048,
						uploaded_at: '2026-11-17 10:00:00',
					},
				],
			},
		],
	})

	beforeEach(() => {
		state.listPayload.quiz_files = []
	})

	it('renders each quiz bundle as its own labeled section beside the common files', async () => {
		state.listPayload.quiz_files = bundlePayload().quiz_files
		const wrapper = await render()
		expect(wrapper.find('[data-testid="quiz-bundle-QUIZ-9"]').exists()).toBe(true)
		expect(wrapper.text()).toContain('Quiz files')
		expect(wrapper.text()).toContain('Written solutions test')
		const link = wrapper.find('[data-testid="quiz-bundle-download-att-9"]')
		expect(link.exists()).toBe(true)
		expect(link.attributes('href')).toContain(
			'lms.lms.homework_attachments.download_quiz_bundle_file'
		)
		expect(link.attributes('href')).toContain('assignment=hw-1')
		expect(link.attributes('href')).toContain('attachment=att-9')
		wrapper.unmount()
	})

	it('keeps the bundle sections away from the common solution rows', async () => {
		state.listPayload.quiz_files = bundlePayload().quiz_files
		const wrapper = await render()
		expect(wrapper.find('[data-testid="solution-file-row-1"]').exists()).toBe(true)
		// The quiz file rides only its own block, never the common list.
		expect(wrapper.find('[data-testid="solution-file-att-9"]').exists()).toBe(false)
		wrapper.unmount()
	})

	it('offers the combined ZIP export to the teacher alone', async () => {
		state.listPayload.quiz_files = bundlePayload().quiz_files
		const teacher = await mount(Panel, {
			props: { detail: { data: { name: 'hw-1', viewer_can_teach: true } } },
			global: { mocks: { __: (s: string) => s } },
		})
		await flushPromises()
		expect(teacher.find('[data-testid="assignment-archive-button"]').exists()).toBe(true)
		teacher.unmount()

		const student = await render()
		expect(student.find('[data-testid="assignment-archive-button"]').exists()).toBe(false)
		student.unmount()
	})
})

describe('HomeworkSolutionFiles (teacher gallery + archive, card #45)', () => {
	beforeEach(() => {
		state.listPayload = teacherPayload()
	})

	it('renders the photo gallery for the teacher scope only', async () => {
		const wrapper = await render(true)
		expect(wrapper.find('[data-testid="solution-gallery"]').exists()).toBe(true)
		const photo = wrapper.find('[data-testid="solution-photo-row-1"]')
		expect(photo.exists()).toBe(true)
		const image = photo.find('img')
		expect(image.attributes('src')).toBe('/private/files/page-1.png')
		wrapper.unmount()

		const asStudent = await render(false)
		expect(asStudent.find('[data-testid="solution-gallery"]').exists()).toBe(false)
		asStudent.unmount()
	})

	it('opens a gallery photo full-size and offers the raw file', async () => {
		const wrapper = await render(true)
		await wrapper.find('[data-testid="solution-photo-row-1"]').trigger('click')
		const lightbox = wrapper.find('[data-testid="solution-photo-lightbox"]')
		expect(lightbox.exists()).toBe(true)
		const full = wrapper.find('[data-testid="solution-photo-full"]')
		expect(full.attributes('src')).toBe('/private/files/page-1.png')
		const open = wrapper.find('[data-testid="solution-photo-open"]')
		expect(open.attributes('href')).toBe('/private/files/page-1.png')
		await wrapper.find('[data-testid="solution-photo-close"]').trigger('click')
		expect(wrapper.find('[data-testid="solution-photo-lightbox"]').exists()).toBe(false)
		wrapper.unmount()
	})

	it('steps through photos and skips documents', async () => {
		const payload = teacherPayload()
		payload.rows.push({
			...payload.rows[0],
			name: 'row-3',
			file_name: 'PAGE-3.JPG',
			file_url: '/private/files/PAGE-3.JPG',
		})
		state.listPayload = payload
		const wrapper = await render(true)
		await wrapper.get('[data-testid="solution-photo-row-1"]').trigger('click')
		await wrapper.get('[aria-label="Next image"]').trigger('click')
		expect(wrapper.get('[data-testid="solution-photo-full"]').attributes('src')).toBe(
			'/private/files/PAGE-3.JPG'
		)
		await wrapper.get('[aria-label="Previous image"]').trigger('click')
		expect(wrapper.get('[data-testid="solution-photo-full"]').attributes('src')).toBe(
			'/private/files/page-1.png'
		)
		wrapper.unmount()
	})

	it('links the streamed zip archive for the teacher and the student', async () => {
		const wrapper = await render(true)
		const link = wrapper.find('[data-testid="solution-archive-download"]')
		expect(link.exists()).toBe(true)
		expect(link.attributes('href')).toBe(
			'/api/method/lms.lms.homework_attachments.download_solution_archive?assignment=hw-1'
		)
		wrapper.unmount()

		const asStudent = await render(false)
		expect(asStudent.find('[data-testid="solution-archive-download"]').exists()).toBe(true)
		asStudent.unmount()
	})

	it('hides the archive link while there is nothing to archive', async () => {
		state.listPayload = { rows: [], used: 0, remaining: 0, quota: 100 * 1024 * 1024, can_upload: false }
		const wrapper = await render(true)
		expect(wrapper.find('[data-testid="solution-archive-download"]').exists()).toBe(false)
		wrapper.unmount()
	})
})

vi.mock('@/components/Layouts/pages/PageHeader.vue', () => ({ default: { template: '<div />' } }))
vi.mock('@/components/HomeworkQuizReviews.vue', () => ({ default: {} }))
vi.mock('@/components/HomeworkAttempts.vue', () => ({ default: {} }))

const renderHomeworkRoute = async () => {
	const router = createRouter({
		history: createMemoryHistory(),
		routes: routes.filter(route => ['HomeworkDetail', 'QuizPage', 'Lesson'].includes(String(route.name))),
	})
	await router.push('/homework/assignment/hw-1')
	const wrapper = mount(RouterView, {
		global: {
			plugins: [router],
			mocks: { __: (s: string) => s },
			provide: { $user: { data: { name: 'Student' } }, $dayjs: vi.fn() },
			stubs: { Dialog: true, HomeworkKeys: true, GraderPanel: true },
		},
	})
	await flushPromises()
	return { wrapper, router }
}

it('lets the teacher copy the current assignment URL directly from the card header', async () => {
	state.viewerCanTeach = true
	const { wrapper, router } = await renderHomeworkRoute()
	const button = () => wrapper.get('article header [data-testid="copy-student-link"]')
	expect(button().text()).toBe('Copy link for student')
	await button().trigger('click')
	await flushPromises()
	expect(copyText).toHaveBeenLastCalledWith(`${location.origin}/lms/homework/assignment/hw-1`)
	expect(button().text()).toBe('Link copied')

	await router.push('/homework/assignment/hw-2')
	await flushPromises()
	expect(button().text()).toBe('Copy link for student')
	await button().trigger('click')
	expect(copyText).toHaveBeenLastCalledWith(`${location.origin}/lms/homework/assignment/hw-2`)
	wrapper.unmount()
})

it.each([
	{ scenario: 'students', viewerCanTeach: false, cancelled: false },
	{ scenario: 'recalled homework', viewerCanTeach: true, cancelled: true },
])('hides the copy button for $scenario', async ({ viewerCanTeach, cancelled }) => {
	state.viewerCanTeach = viewerCanTeach
	state.cancelled = cancelled
	const { wrapper } = await renderHomeworkRoute()
	expect(wrapper.get('article header').find('[data-testid="copy-student-link"]').exists()).toBe(false)
	wrapper.unmount()
})

it('targets the current homework after direct navigation and Back', async () => {
	const { wrapper, router } = await renderHomeworkRoute()
	await router.push('/homework/assignment/hw-2')
	await flushPromises()
	await pick(wrapper, [['second.png', 1]])
	router.back()
	await flushPromises()
	await pick(wrapper, [['first.png', 1]])
	expect(state.upload.mock.calls.map(([, options]) => options.docname)).toEqual(['hw-2', 'hw-1'])
	wrapper.unmount()
})

it('keeps pending files on the original card and sends new picks to the next homework', async () => {
	const { wrapper, router } = await renderHomeworkRoute()
	let finish!: () => void
	state.upload.mockImplementationOnce(() => new Promise<void>(resolve => { finish = resolve }))
	await pick(wrapper, [['a.png', 1], ['b.png', 1]])
	await router.push('/homework/assignment/hw-2')
	await flushPromises()
	expect(queueStatus(wrapper)).toEqual([])
	await pick(wrapper, [['c.png', 1]])
	finish()
	await flushPromises()
	expect(state.upload.mock.calls.map(([file, options]) => [file.name, options.docname])).toEqual([
		['a.png', 'hw-1'],
		['c.png', 'hw-2'],
		['b.png', 'hw-1'],
	])
	wrapper.unmount()
})

it('keeps instructions, optional upload and explicit submission after the last credit', async () => {
	state.card = {
		details: 'Check the units',
		manual_submission: true,
		total_requirements: 1, completed_requirements: 1,
		requirements: [{ requirement_type: 'Open Lesson', label: 'Lesson', status: 'Completed' }],
	}
	state.listPayload = { ...studentPayload(), rows: [] }
	const { wrapper } = await renderHomeworkRoute()
	const header = wrapper.get('[data-testid="homework-detail"] header')
	expect(header.get('[data-testid="homework-comment"]').text()).toContain('Check the units')
	expect(header.html().indexOf('homework-comment')).toBeLessThan(wrapper.get('article').html().indexOf('homework-next-step'))
	const submit = wrapper.get('[data-testid="solution-submit-button"]')
	expect(submit.isVisible()).toBe(true)
	expect(submit.attributes('disabled')).toBeUndefined()
	expect(state.calls.methods).not.toContain('lms.lms.homework_api.submit_homework_solution')
	expect(wrapper.find('[data-testid="solution-upload-button"]').exists()).toBe(true)
	wrapper.unmount()
})

it.each([false, true])('sends 5 of 6 only on click, including rework (revision=%s)', async revision => {
	state.card = {
		manual_submission: false, needs_revision: revision, require_solution: true,
		total_requirements: 6, completed_requirements: 5,
		requirements: Array.from({ length: 6 }, (_, id) => ({
			id: String(id + 1), requirement_type: 'Open Lesson', label: 'Lesson ' + id,
			status: id === 5 ? 'Pending' : 'Completed',
		})),
	}
	state.listPayload = { ...studentPayload(), rows: [] }
	const { wrapper } = await renderHomeworkRoute()
	const method = revision ? 'lms.lms.homework_api.resubmit_homework' : 'lms.lms.homework_api.submit_homework_solution'
	const button = wrapper.get(revision ? '[data-testid="resubmit-button"]' : '[data-testid="solution-submit-button"]')
	expect(wrapper.get('article progress').attributes('value')).toBe('5')
	expect(button.text()).toBe('Hand in for review')
	expect(button.isVisible()).toBe(true)
	expect(state.calls.methods).not.toContain(method)
	await Promise.all([button.trigger('click'), button.trigger('click')])
	await flushPromises()
	expect(state.calls.methods.filter(name => name === method)).toHaveLength(1)
	wrapper.unmount()
})

it.each(['Review', 'Done'])('hides submission when status is %s', async status => {
	state.card = { status }
	const { wrapper } = await renderHomeworkRoute()
	expect(wrapper.find('[data-testid="solution-submit-panel"]').exists()).toBe(false)
	wrapper.unmount()
})

it.each([false, true])('counts six credits without a seventh file requirement (attached=%s)', async attached => {
	state.viewerCanTeach = true
	state.card = {
		require_solution: true, manual_submission: true, has_solution: attached,
		total_requirements: 6, completed_requirements: 6,
		requirements: Array.from({ length: 6 }, (_, id) => ({
			id: String(id + 1), requirement_type: id < 4 ? 'Open Lesson' : 'Pass Quiz',
			label: 'Task ' + id, status: 'Completed',
		})),
	}
	const { wrapper } = await renderHomeworkRoute()
	const progress = wrapper.get('article progress')
	expect(progress.attributes('max')).toBe('6')
	expect(progress.attributes('value')).toBe('6')
	wrapper.unmount()
})

it('requires an attachment for a file-only task and suppresses empty notes', async () => {
	state.card = { details: '<p><br></p>', manual_submission: true, require_solution: true }
	state.listPayload = { ...studentPayload(), rows: [] }
	const { wrapper } = await renderHomeworkRoute()
	expect(wrapper.find('[data-testid="homework-comment"]').exists()).toBe(false)
	expect(wrapper.get('[data-testid="required-file-notice"]').text()).toContain('прикрепите хотя бы один файл')
	expect(wrapper.get('[data-testid="solution-submit-button"]').attributes('disabled')).toBeDefined()
	wrapper.unmount()
})

it('keeps the original instructions under the new revision comment', async () => {
	state.card = { needs_revision: 1, details: 'First note', last_revision_comment: 'Correct the units' }
	const { wrapper } = await renderHomeworkRoute()
	expect(wrapper.get('[data-testid="revision-banner"]').text()).toContain('Correct the units')
	expect(wrapper.get('article header').text()).toContain('First note')
	expect(wrapper.find('[data-testid="resubmit-button"]').exists()).toBe(true)
	wrapper.unmount()
})

it('opens the embedded quiz directly when the lesson is already completed', async () => {
	const lesson = { lesson: 'L1', label: 'Part 1', route: { type: 'lesson', course: 'chem', number: '1-1' } }
	state.card = {
		total_requirements: 4, completed_requirements: 3,
		requirements: [
			{ ...lesson, requirement_type: 'Open Lesson', status: 'Completed' },
			{ ...lesson, requirement_type: 'Pass Quiz', quiz: 'Q1', status: 'Pending' },
			{ requirement_type: 'Open Lesson', lesson: 'L2', label: 'Webinar', status: 'Completed' },
			{ requirement_type: 'Open Lesson', lesson: 'L3', label: 'Practice', status: 'Completed' },
		],
	}
	const { wrapper, router } = await renderHomeworkRoute()
	const link = wrapper.get('[data-testid="homework-next-task"] [data-testid="attempt-Q1"]')
	const target = router.resolve(link.attributes('href')!)
	expect(target.name).toBe('QuizPage')
	expect(target.params.quizID).toBe('Q1')
	expect(target.query.hw).toBe('hw-1')
	expect(wrapper.get('article').text().match(/Part 1/g)).toHaveLength(1)
	expect(wrapper.find('[data-testid="accept-button"]').exists()).toBe(false)
	wrapper.unmount()
})

it.each(['To Do', 'In Progress', 'Review', 'Done'])('shows teacher acceptance only for open work (%s)', async status => {
	state.viewerCanTeach = true
	state.card = { status }
	const { wrapper } = await renderHomeworkRoute()
	expect(wrapper.find('[data-testid="accept-button"]').exists()).toBe(status !== 'Done')
	wrapper.unmount()
})
