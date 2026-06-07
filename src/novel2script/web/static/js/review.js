/**
 * Review actions helper - provides confirm dialogs for accept/reject/skip.
 *
 * Used as a companion to the inline review script in review.html.
 * Provides bulk-action support and keyboard shortcuts.
 */

/**
 * Show a confirm dialog and resolve a note.
 * @param {number} idx - Note index
 * @param {string} action - "accept", "reject", or "skip"
 */
function confirmResolveNote(idx, action) {
    const labels = { accept: '接受', reject: '拒绝', skip: '跳过' };
    if (confirm(`确认要${labels[action] || action}这条笔记吗？`)) {
        resolveNote(idx, action);
    }
}

/**
 * Bulk accept all minor-severity pending notes.
 */
async function acceptAllMinor() {
    if (!confirm('确认要接受所有"次要"严重程度的待处理笔记吗？')) return;

    const pending = [];
    for (let i = 0; i < allNotes.length; i++) {
        const n = allNotes[i];
        if (n.severity === 'minor' && (n.resolution || 'pending') === 'pending') {
            pending.push(i);
        }
    }

    for (const idx of pending) {
        await resolveNoteSilent(idx, 'accept');
    }

    applyFilters();
    alert(`已处理 ${pending.length} 条笔记`);
}

async function resolveNoteSilent(idx, action) {
    try {
        await fetch(`/api/tasks/${taskId}/review/${idx}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: action }),
        });
        const note = allNotes[idx];
        if (note) {
            note.resolution = action === 'skip' ? 'pending' : action + 'ed';
        }
    } catch (e) {
        console.error('Failed to resolve note', idx, e);
    }
}
