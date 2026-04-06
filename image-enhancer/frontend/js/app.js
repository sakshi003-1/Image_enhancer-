/**
 * app.js — PixelForge AI Image Enhancer
 *
 * Orchestrates:
 *   1. Drag-and-drop / click-to-browse upload with live preview
 *   2. Enhancement option selection
 *   3. Upload → process → poll flow with animated progress
 *   4. Before/after comparison slider with metrics
 *   5. Download button
 *   6. Error handling with dismissible toast
 */

(() => {
  'use strict';

  // ── DOM references ─────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);

  const uploadZone      = $('uploadZone');
  const fileInput       = $('fileInput');
  const previewContainer = $('previewContainer');
  const previewImage    = $('previewImage');
  const previewMeta     = $('previewMeta');
  const removeFileBtn   = $('removeFile');

  const btnEnhance      = $('btnEnhance');

  const stepUpload      = $('step-upload');
  const stepOptions     = $('step-options');
  const stepProgress    = $('step-progress');
  const stepResults     = $('step-results');

  const progressStatus  = $('progressStatus');
  const progressSteps   = {
    upload: $('ps-upload'),
    denoise: $('ps-denoise'),
    sr:      $('ps-sr'),
    color:   $('ps-color'),
    done:    $('ps-done'),
  };

  const imgBefore       = $('imgBefore');
  const imgAfter        = $('imgAfter');
  const downloadBtn     = $('downloadBtn');
  const btnNew          = $('btnNew');
  const metricsRow      = $('metricsRow');

  const errorToast      = $('errorToast');
  const errorMsg        = $('errorMsg');
  const errorClose      = $('errorClose');

  // ── Application state ─────────────────────────────────────────────────────
  let selectedFile  = null;
  let currentRecord = null;   // the DB record returned by the API

  // ── 1. Upload Zone ─────────────────────────────────────────────────────────

  // Click-to-open file dialog
  uploadZone.addEventListener('click', (e) => {
    if (e.target === removeFileBtn || removeFileBtn.contains(e.target)) return;
    fileInput.click();
  });

  // Keyboard activation
  uploadZone.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      fileInput.click();
    }
  });

  // File chosen via dialog
  fileInput.addEventListener('change', () => {
    if (fileInput.files.length) handleFileSelected(fileInput.files[0]);
  });

  // Drag & Drop
  uploadZone.addEventListener('dragenter', (e) => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
  uploadZone.addEventListener('dragover',  (e) => { e.preventDefault(); uploadZone.classList.add('drag-over'); });
  uploadZone.addEventListener('dragleave', ()  => uploadZone.classList.remove('drag-over'));
  uploadZone.addEventListener('drop', (e) => {
    e.preventDefault();
    uploadZone.classList.remove('drag-over');
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelected(file);
  });

  // Remove selected file
  removeFileBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    clearFile();
  });

  function handleFileSelected(file) {
    // Client-side validation
    const allowed = ['image/jpeg', 'image/png', 'image/webp'];
    if (!allowed.includes(file.type)) {
      showError('Please upload a JPG, PNG, or WebP image.');
      return;
    }
    const maxBytes = 10 * 1024 * 1024;
    if (file.size > maxBytes) {
      showError(`File is too large (${formatBytes(file.size)}). Maximum: 10 MB.`);
      return;
    }

    selectedFile = file;

    // Show preview
    const reader = new FileReader();
    reader.onload = (e) => {
      previewImage.src = e.target.result;
      previewContainer.classList.remove('hidden');
    };
    reader.readAsDataURL(file);

    // Show meta
    const img = new Image();
    img.onload = () => {
      previewMeta.innerHTML = `
        <span>📄 ${escapeHtml(file.name)}</span>
        <span>📐 ${img.width} × ${img.height} px</span>
        <span>💾 ${formatBytes(file.size)}</span>
      `;
    };
    img.src = URL.createObjectURL(file);

    btnEnhance.disabled = false;
    hideError();
  }

  function clearFile() {
    selectedFile = null;
    fileInput.value = '';
    previewImage.src = '';
    previewContainer.classList.add('hidden');
    previewMeta.innerHTML = '';
    btnEnhance.disabled = true;
  }

  // ── 2. Collect Enhancement Options ────────────────────────────────────────

  function getEnhancements() {
    return {
      denoise:          document.getElementById('opt-denoise').checked,
      super_resolution: document.getElementById('opt-sr').checked,
      color_enhance:    document.getElementById('opt-color').checked,
    };
  }

  // ── 3. Enhance Button ─────────────────────────────────────────────────────

  btnEnhance.addEventListener('click', startEnhancement);

  async function startEnhancement() {
    if (!selectedFile) return;
    hideError();

    // Switch to progress view
    stepUpload.classList.add('hidden');
    stepOptions.classList.add('hidden');
    stepResults.classList.add('hidden');
    stepProgress.classList.remove('hidden');

    resetProgressSteps();
    setProgressStatus('Uploading image…');
    markStep('upload', 'active');

    // ── Step 1: Upload ──────────────────────────────────────────────────────
    const { data: uploadData, error: uploadError } = await API.uploadImage(
      selectedFile,
      (pct) => setProgressStatus(`Uploading… ${pct}%`)
    );

    if (uploadError) {
      showError('Upload failed: ' + uploadError);
      showUploadForm();
      return;
    }

    markStep('upload', 'done');
    currentRecord = uploadData;
    setProgressStatus('Processing with AI pipeline…');

    // ── Step 2: Trigger processing ─────────────────────────────────────────
    const enhancements = getEnhancements();
    const { error: processError } = await API.processImage(uploadData.id, enhancements);

    if (processError) {
      showError('Failed to start processing: ' + processError);
      showUploadForm();
      return;
    }

    // Animate progress steps while polling
    animateProcessingSteps(enhancements);

    // ── Step 3: Poll until done ────────────────────────────────────────────
    const { data: finalRecord, error: pollError } = await API.pollUntilDone(
      uploadData.id,
      (status) => setProgressStatus(`Status: ${status}…`)
    );

    if (pollError) {
      showError('Processing error: ' + pollError);
      showUploadForm();
      return;
    }

    markStep('done', 'done');
    setProgressStatus('Enhancement complete!');

    await sleep(600);

    // ── Step 4: Show results ───────────────────────────────────────────────
    showResults(finalRecord);
  }

  // Animates the pipeline steps with staggered delays for a nice UX
  async function animateProcessingSteps(enhancements) {
    await sleep(800);
    if (enhancements.denoise) {
      markStep('denoise', 'active');
      setProgressStatus('Applying AI noise reduction…');
      await sleep(1200);
      markStep('denoise', 'done');
    }
    if (enhancements.super_resolution) {
      markStep('sr', 'active');
      setProgressStatus('Running ESRGAN super-resolution…');
      await sleep(2000);
      markStep('sr', 'done');
    }
    if (enhancements.color_enhance) {
      markStep('color', 'active');
      setProgressStatus('Correcting colours and contrast…');
      await sleep(1000);
      markStep('color', 'done');
    }
  }

  // ── 4. Show Results ───────────────────────────────────────────────────────

  async function showResults(record) {
    const beforeUrl = API.imageUrl(record.upload_path);
    const afterUrl  = API.imageUrl(record.processed_path);

    // Preload both images before revealing the comparison
    await Promise.all([preloadImage(beforeUrl), preloadImage(afterUrl)]);

    imgBefore.src = beforeUrl;
    imgAfter.src  = afterUrl;

    // Set up download link
    downloadBtn.href     = afterUrl;
    downloadBtn.download = 'pixelforge-enhanced.png';

    // Show the results section
    stepProgress.classList.add('hidden');
    stepResults.classList.remove('hidden');

    // Initialise comparison slider
    Comparison.init();

    // Fetch and display metrics
    loadMetrics(record.id);
  }

  async function loadMetrics(imageId) {
    const { data, error } = await API.getMetrics(imageId);
    if (error || !data?.metrics) return;

    const m = data.metrics;
    const chips = [];

    if (m.original_sharpness !== undefined && m.enhanced_sharpness !== undefined) {
      const sharpDelta = ((m.enhanced_sharpness - m.original_sharpness) / (m.original_sharpness || 1) * 100).toFixed(0);
      chips.push({
        label: 'Sharpness',
        val: m.enhanced_sharpness.toFixed(1),
        change: sharpDelta > 0 ? `+${sharpDelta}%` : `${sharpDelta}%`,
      });
    }
    if (m.original_brightness !== undefined && m.enhanced_brightness !== undefined) {
      const brightDelta = (m.enhanced_brightness - m.original_brightness).toFixed(1);
      chips.push({
        label: 'Brightness',
        val: m.enhanced_brightness.toFixed(1),
        change: brightDelta >= 0 ? `+${brightDelta}` : `${brightDelta}`,
      });
    }
    if (m.psnr_db !== undefined && m.psnr_db !== null) {
      chips.push({ label: 'PSNR', val: `${m.psnr_db} dB`, change: '' });
    }

    metricsRow.innerHTML = chips.map((c) => `
      <div class="metric-chip">
        <div class="metric-chip__label">${c.label}</div>
        <div class="metric-chip__val">${c.val}</div>
        ${c.change ? `<div class="metric-chip__change">${c.change}</div>` : ''}
      </div>
    `).join('');
  }

  // ── 5. New Image ──────────────────────────────────────────────────────────

  btnNew.addEventListener('click', () => {
    Comparison.destroy();
    metricsRow.innerHTML = '';
    clearFile();
    currentRecord = null;
    showUploadForm();
  });

  function showUploadForm() {
    stepProgress.classList.add('hidden');
    stepResults.classList.add('hidden');
    stepUpload.classList.remove('hidden');
    stepOptions.classList.remove('hidden');
  }

  // ── 6. Error Toast ────────────────────────────────────────────────────────

  errorClose.addEventListener('click', hideError);

  function showError(message) {
    errorMsg.textContent = message;
    errorToast.classList.remove('hidden');
    // Auto-dismiss after 8 seconds
    setTimeout(hideError, 8000);
  }

  function hideError() {
    errorToast.classList.add('hidden');
  }

  // ── Progress Helpers ──────────────────────────────────────────────────────

  function resetProgressSteps() {
    Object.values(progressSteps).forEach((el) => {
      el.classList.remove('ps-step--active', 'ps-step--done');
    });
  }

  function markStep(key, state) {
    const el = progressSteps[key];
    if (!el) return;
    el.classList.remove('ps-step--active', 'ps-step--done');
    if (state === 'active') el.classList.add('ps-step--active');
    if (state === 'done')   el.classList.add('ps-step--done');
  }

  function setProgressStatus(text) {
    if (progressStatus) progressStatus.textContent = text;
  }

  // ── Utilities ─────────────────────────────────────────────────────────────

  function formatBytes(bytes) {
    if (bytes < 1024)       return bytes + ' B';
    if (bytes < 1048576)    return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / 1048576).toFixed(1) + ' MB';
  }

  function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  function preloadImage(url) {
    return new Promise((resolve) => {
      const img = new Image();
      img.onload  = resolve;
      img.onerror = resolve;  // resolve even on error so we don't block
      img.src = url;
    });
  }

  function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
  }
})();
