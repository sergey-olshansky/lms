// The server counts course requirements. The optional written task is a
// separate requirement and contributes exactly one item to the UI.
export function workProgress(work, attached = work.has_solution) {
	const total = Number(work.total_requirements || 0) + Number(Boolean(work.require_solution))
	const completed = Number(work.completed_requirements || 0) + Number(Boolean(work.require_solution && attached))
	return { completed, total }
}

export function requirementDone(row) {
	return ['Completed', 'Completed Earlier'].includes(row.status)
}

export function pendingRequirement(row) {
	return row.requirement_type !== 'Reference' && !requirementDone(row) &&
		(!row.folder_empty || row.status === 'Unavailable')
}

export function homeworkStatus(status, revision = false) {
	if (revision) return __('Homework needs changes')
	return ({
		'To Do': __('Homework to do'),
		'In Progress': __('Homework in progress'),
		Review: __('Homework in review'),
		Done: __('Accepted homework'),
	})[status] || status
}

export function mayAccept(work) {
	return work && !work.cancelled && ['To Do', 'In Progress', 'Review'].includes(work.status)
}
