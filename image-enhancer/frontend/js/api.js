/**
 * api.js — REST client for the AI Image Enhancer backend.
 *
 * All calls return a result object: { data, error }
 * Callers check `error` first; if non-null the request failed.
 */

const API = (() => {
  // ── Base URL — change this to your backend address ────────────────────────
  const BASE_URL = window.API_BASE_URL || 'http://localhost:8000/api/v1';

  // ── Internal helper ───────────────────────────────────────────────────────

  /**
   * Wraps fetch with consistent error handling.
   * Returns { data: <parsed JSON>, error: null }  on success
   *         { data: null, error: <message string> } on failure
   */
  async function request(url, options = {}) {
    try {
      const res = await fetch(url, {
        headers: { 'Accept': 'application/json', ...options.headers },
        ...options,
      });

      // Parse JSON regardless of status so we can read error details
      let body = null;
      const contentType = res.headers.get('content-type') || '';
      if (contentType.includes('application/json')) {
        body = await res.json();
      }

      if (!res.ok) {
        const detail = body?.detail || body?.message || `HTTP ${res.status}`;
        return { data: null, error: String(detail) };
      }

      return { data: body, error: null };
    } catch (err) {
      // Network-level errors (CORS, DNS, timeout…)
      if (err.name === 'TypeError' && err.message.includes('fetch')) {
        return {
          data: null,
          error: 'Cannot reach the backend. Is the server running on ' + BASE_URL + '?',
        };
      }
      return { data: null, error: err.message || 'Unknown error' };
    }
  }

  // ── Public API ─────────────────────────────────────────────────────────────

  /**
   * Upload an image file to the backend.
   *
   * @param {File} file — the image File object from the input element
   * @param {function} [onProgress] — optional callback(percent: number)
   * @returns {Promise<{data, error}>}
   */
  async function uploadImage(file, onProgress) {
    const formData = new FormData();
    formData.append('file', file);

    // Use XMLHttpRequest instead of fetch so we can track upload progress
    return new Promise((resolve) => {
      const xhr = new XMLHttpRequest();

      xhr.upload.addEventListener('progress', (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      });

      xhr.addEventListener('load', () => {
        try {
          const body = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve({ data: body, error: null });
          } else {
            const detail = body?.detail || `HTTP ${xhr.status}`;
            resolve({ data: null, error: String(detail) });
          }
        } catch {
          resolve({ data: null, error: `Upload failed (HTTP ${xhr.status})` });
        }
      });

      xhr.addEventListener('error', () => {
        resolve({ data: null, error: 'Network error during upload' });
      });

      xhr.addEventListener('timeout', () => {
        resolve({ data: null, error: 'Upload timed out' });
      });

      xhr.timeout = 120_000; // 2 minutes
      xhr.open('POST', `${BASE_URL}/images/upload`);
      xhr.send(formData);
    });
  }

  /**
   * Trigger the AI enhancement pipeline for a previously uploaded image.
   *
   * @param {string} imageId — UUID returned by uploadImage
   * @param {object} enhancements — { denoise, super_resolution, color_enhance }
   * @returns {Promise<{data, error}>}
   */
  async function processImage(imageId, enhancements) {
    return request(`${BASE_URL}/images/${imageId}/process`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enhancements }),
    });
  }

  /**
   * Poll the image record until status is 'done' or 'failed'.
   *
   * @param {string} imageId
   * @param {function} [onStatusChange] — callback(status: string)
   * @param {number} [intervalMs=1500] — polling interval
   * @param {number} [maxAttempts=60]  — give up after this many polls (90 sec)
   * @returns {Promise<{data, error}>}
   */
  async function pollUntilDone(imageId, onStatusChange, intervalMs = 1500, maxAttempts = 60) {
    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      await sleep(intervalMs);

      const { data, error } = await getImage(imageId);
      if (error) return { data: null, error };

      onStatusChange && onStatusChange(data.status);

      if (data.status === 'done')   return { data, error: null };
      if (data.status === 'failed') return { data: null, error: data.error_message || 'Processing failed' };
    }
    return { data: null, error: 'Processing timed out after 90 seconds' };
  }

  /**
   * Fetch a single image record.
   * @param {string} imageId
   * @returns {Promise<{data, error}>}
   */
  async function getImage(imageId) {
    return request(`${BASE_URL}/images/${imageId}`);
  }

  /**
   * Fetch quality metrics for a completed image.
   * @param {string} imageId
   * @returns {Promise<{data, error}>}
   */
  async function getMetrics(imageId) {
    return request(`${BASE_URL}/images/${imageId}/metrics`);
  }

  /**
   * Build the full URL for a stored image given its relative path.
   * e.g. 'uploads/abc.jpg' → 'http://localhost:8000/uploads/abc.jpg'
   */
  function imageUrl(relativePath) {
    if (!relativePath) return '';
    const cleanPath = relativePath.replace(/^\.\//, '').replace(/^\//, '');
    return `http://localhost:8000/${cleanPath}`;
  }

  // ── Utilities ─────────────────────────────────────────────────────────────
  function sleep(ms) {
    return new Promise((res) => setTimeout(res, ms));
  }

  // ── Exports ───────────────────────────────────────────────────────────────
  return { uploadImage, processImage, pollUntilDone, getImage, getMetrics, imageUrl };
})();
