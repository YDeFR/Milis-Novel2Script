/**
 * File upload with drag-and-drop support.
 *
 * Attaches to #drop-zone and #file-input elements on the page.
 * On successful upload, redirects to the task detail page.
 */

(function () {
    'use strict';

    var dropZone = document.getElementById('drop-zone');
    var fileInput = document.getElementById('file-input');
    var statusDiv = document.getElementById('upload-status');
    var statusMsg = document.getElementById('upload-msg');

    if (!dropZone || !fileInput) return;

    // Click to select file
    dropZone.addEventListener('click', function () {
        fileInput.click();
    });

    fileInput.addEventListener('change', function () {
        if (fileInput.files.length > 0) {
            uploadFile(fileInput.files[0]);
        }
    });

    // Drag and drop events
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(function (evt) {
        dropZone.addEventListener(evt, function (e) {
            e.preventDefault();
            e.stopPropagation();
        });
    });

    ['dragenter', 'dragover'].forEach(function (evt) {
        dropZone.addEventListener(evt, function () {
            dropZone.classList.add('drag-over');
        });
    });

    ['dragleave', 'drop'].forEach(function (evt) {
        dropZone.addEventListener(evt, function () {
            dropZone.classList.remove('drag-over');
        });
    });

    dropZone.addEventListener('drop', function (e) {
        var files = e.dataTransfer.files;
        if (files.length > 0) {
            uploadFile(files[0]);
        }
    });

    function uploadFile(file) {
        if (!file.name.endsWith('.txt')) {
            showToast('请上传 .txt 文件', 'error');
            return;
        }

        statusDiv.classList.remove('hidden');
        statusMsg.textContent = '上传中...';

        var formData = new FormData();
        formData.append('file', file);

        fetch('/api/tasks/upload', {
            method: 'POST',
            body: formData,
        })
            .then(function (res) {
                if (!res.ok) {
                    return res.json().then(function (err) {
                        throw new Error(err.detail || '上传失败');
                    });
                }
                return res.json();
            })
            .then(function (data) {
                statusMsg.textContent = '上传成功! 跳转中...';
                showToast('上传成功', 'success');
                setTimeout(function () {
                    window.location.href = '/tasks/' + data.task.id;
                }, 500);
            })
            .catch(function (err) {
                statusDiv.classList.add('hidden');
                showToast(err.message || '上传失败', 'error');
            });
    }

    function showToast(msg, type) {
        var container = document.getElementById('toast-container');
        if (!container) return;
        var toast = document.createElement('div');
        var colors = {
            success: 'bg-green-500',
            error: 'bg-red-500',
        };
        toast.className = (colors[type] || 'bg-gray-700') +
            ' text-white px-4 py-2 rounded-lg shadow-lg text-sm transition-opacity duration-300';
        toast.textContent = msg;
        container.appendChild(toast);
        setTimeout(function () {
            toast.style.opacity = '0';
            setTimeout(function () {
                toast.remove();
            }, 300);
        }, 3000);
    }
})();
