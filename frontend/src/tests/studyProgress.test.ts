import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import QuizGroups from '@/pages/QuizGroups.vue'
import StudyProgress from '@/pages/StudyProgress.vue'
import ScoreGrid from '@/components/Study/ScoreGrid.vue'

const state = vi.hoisted(() => ({
	call: vi.fn(),
	query: {} as Record<string, string>,
	push: vi.fn(),
}))
vi.mock('vue-router', () => ({
	useRouter: () => ({ push: state.push }),
	useRoute: () => state,
}))
vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot/></button>' },
	Checkbox: { template: '<span/>' },
	call: state.call,
	toast: { error: vi.fn() },
}))
vi.mock('@/components/Layouts/pages/PageHeader.vue', () => ({
	default: { template: '<header><slot name="actions"/></header>' },
}))
vi.mock('@/components/HomeworkStudentPicker.vue', () => ({
	default: { template: '<span/>' },
}))
const global = {
	provide: { $user: { data: { name: 'example', is_instructor: false } } },
	stubs: { RouterLink: { template: '<a><slot/></a>' } },
}
const groups = [
	{ name: 'g', title: 'ЕГЭ · Тренажёры', kind: 'drill', count: 45 },
]
const quizzes = Array.from({ length: 45 }, (_, i) => ({
	name: 'quiz' + i,
	title: 'Банк заданий ЕГЭ\nТренажер задания ' + (i + 1) + '_часть1',
	task_number: i + 1,
	groups: ['g'],
	size: 30,
	modified: '2026-01-01',
}))
const attempt = {
	name: '1',
	creation: '2026-12-08 10:00',
	title: 'Вариант',
	score: 0,
	maximum: 1,
	method: 'pending',
	checked: 1,
	cells: [
		{ n: 1, marks: 0, maximum: 1 },
		{ n: 2, marks: null, maximum: 2 },
	],
}

describe('Study workflow', () => {
	beforeEach(() => {
		vi.stubGlobal('__', (v: string) => v)
		vi.stubGlobal(
			'ResizeObserver',
			class {
				observe() {}
				disconnect() {}
			}
		)
		state.call.mockReset()
		state.query = {}
	})
	it('opens the whole group with working numeric search and no intermediate picker', async () => {
		state.query = { group: 'g' }
		state.call.mockResolvedValue({ groups, quizzes })
		const w = mount(QuizGroups, { global })
		await flushPromises()
		expect(w.findAll('.quiz-row')).toHaveLength(45)
		expect(
			w.findAll('.quiz-row').every((r) => r.text().includes('Назначить'))
		).toBe(true)
		await w.get('input[type=search]').setValue('№ 2')
		expect(w.findAll('.quiz-row')).toHaveLength(1)
		expect(w.get('.quiz-row').text()).toContain('задания 2_')
		w.unmount()
	})
	it('ignores a forged student, overview and staff action in the learner view', async () => {
		state.query = { student: 'someone-else', overview: '1' }
		state.call.mockResolvedValue({
			groups,
			student: { first_name: 'Ира' },
			stars: 2,
			summary: {
				assisted: true,
				attempts: 3,
				strengths: ['Электролиз'],
				error_count: 1,
				focus: [
					{
						title: 'Тест по химии',
						n: 5,
						skill: 'Определить степень окисления серы',
						date: '2026-12-11',
						marks: 0,
						maximum: 2,
					},
				],
			},
			homework: { accepted: 2, issued: 3 },
			attempts: [attempt],
		})
		const w = mount(StudyProgress, { global })
		await flushPromises()
		expect(state.call).toHaveBeenCalledWith(
			'lms.lms.study_progress.progress',
			expect.objectContaining({ member: '', oldest: 0 })
		)
		expect(w.text()).toContain('Моя статистика')
		expect(w.text()).toContain('Электролиз')
		expect(w.get('.issue').text()).toContain(
			'№ 5 · Определить степень окисления серы'
		)
		expect(w.get('.issue').text()).toContain('11.12.2026 · Тест по химии')
		expect(w.get('.stars').text()).toBe('★★')
		expect(w.text()).not.toContain('место')
		expect(w.text()).toContain('67%')
		expect(w.text()).not.toContain('Обзор школы')
		expect(w.text()).not.toContain('Импорт с ИИ')
		expect(w.text()).not.toContain('занятие')
		expect(w.text()).toContain('Ожидает проверки')
		w.unmount()
	})
	it('distinguishes rated, zero and unrated students and opens their details', async () => {
		state.call.mockResolvedValue({
			groups,
			students: [
				{
					first_name: 'Ира',
					name: 'learner',
					rating: 82.5,
					stars: 3,
					test_count: 5,
					correct: 33,
					checked: 40,

					summary: {
						strengths: ['Полимеры'],
						error_count: 1,
						focus: [{ n: 3, skill: 'Составить уравнение' }],
					},
				},
				{
					first_name: 'Оля',
					name: 'second',
					rating: 0,
					stars: 2,
					test_count: 1,
				},
				{ first_name: 'Яна', name: 'third', rating: null, test_count: 0 },
			],
		})
		const w = mount(StudyProgress, {
			global: {
				...global,
				provide: { $user: { data: { name: 't', is_instructor: true } } },
			},
		})
		await flushPromises()
		expect(state.call.mock.calls[0][0]).toBe('lms.lms.study_progress.roster')
		expect(w.text()).toContain('Импорт с ИИ')
		const cards = w.findAll('.student')
		expect(cards[0].text()).toContain('82,5%')
		expect(cards[0].text()).toContain('Верно 33 из 40')
		expect(cards[0].get('.stars').text()).toBe('★★★')
		expect(cards[1].get('.stars').text()).toBe('★★')
		expect(cards[2].find('.stars').exists()).toBe(false)
		expect(w.text()).not.toContain('место')
		expect(cards[0].text()).toContain('Полимеры')
		expect(cards[0].text()).toContain('№ 3 · Составить уравнение')
		expect(cards[1].text()).toContain('0%')
		expect(cards[2].text()).toContain('Нет проверенных тестов')
		expect(w.text()).not.toContain('Последний тест')
		await cards[0].trigger('click')
		expect(state.push).toHaveBeenCalledWith(
			expect.objectContaining({
				query: expect.objectContaining({ student: 'learner' }),
			})
		)
		w.unmount()
	})
	it('refreshes after submission and requests inactive pupils separately', async () => {
		vi.useFakeTimers()
		const socket = { on: vi.fn(), off: vi.fn() }
		state.call.mockResolvedValueOnce({ students: [] }).mockResolvedValue({
			students: [
				{
					name: 's',
					first_name: 'Лена',
					stars: 1,
					rating: 100,
					test_count: 1,
					correct: 5,
					checked: 5,
				},
			],
		})
		const w = mount(StudyProgress, {
			global: {
				...global,
				provide: {
					$user: { data: { name: 't', is_instructor: true } },
					$socket: socket,
				},
			},
		})
		try {
			await flushPromises()
			const refresh = socket.on.mock.calls.find(
				([event]) => event === 'study_progress_changed'
			)![1]
			refresh()
			refresh()
			await vi.advanceTimersByTimeAsync(650)
			expect(state.call).toHaveBeenCalledTimes(2)
			expect(w.get('.stars').text()).toBe('★')
			await w.get('.activity-tabs button:last-child').trigger('click')
			expect(state.call).toHaveBeenLastCalledWith(
				'lms.lms.study_progress.roster',
				expect.objectContaining({ inactive: 1 })
			)
		} finally {
			w.unmount()
			vi.useRealTimers()
		}
	})
	it('places scattered marks by question number and never assigns a number to a removed item', () => {
		const cells = [
			{ n: 3, marks: 0, maximum: 1, method: 'auto' },
			{ n: 1, marks: 2, maximum: 2, method: 'teacher' },
			{ n: null, marks: 1, maximum: 1, method: 'auto' },
		]
		const w = mount(ScoreGrid, { props: { attempts: [{ ...attempt, cells }] } })
		expect(w.findAll('[data-position] td').map((el) => el.text())).toEqual([
			'2 / 2', '', '0 / 1',
		])
		w.unmount()
	})

	it('distinguishes zero, ungraded and absent positions across different test lengths', async () => {
		const w = mount(ScoreGrid, {
			props: {
				attempts: [
					attempt,
					{ ...attempt, name: '2', cells: attempt.cells.slice(0, 1) },
				],
			},
		})
		expect(w.get('[data-position="1"] td').text()).toBe('0 / 1')
		expect(w.findAll('[data-position="2"] td').map((el) => el.text())).toEqual([
			'◷',
			'',
		])
		await w.get('.grade').trigger('click')
		expect(w.emitted('detail')?.[0][0]).toEqual(attempt)
		w.unmount()
	})
})
