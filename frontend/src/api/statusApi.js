import axios from 'axios'

const API_BASE_URL = 'http://127.0.0.1:8000'

/**
 * Fetch backend status
 * @returns {Promise<Object>} Status response { state: 'idle' | 'running' | 'done' | 'error' }
 */
export const fetchBackendStatus = async () => {
  try {
    const response = await axios.get(`${API_BASE_URL}/status`, {
      timeout: 5000,
    })
    return {
      success: true,
      data: response.data,
    }
  } catch (error) {
    return {
      success: false,
      error: error.message,
    }
  }
}

/**
 * Check if backend is reachable
 * @returns {Promise<boolean>}
 */
export const checkBackendHealth = async () => {
  try {
    const response = await axios.get(`${API_BASE_URL}/`, {
      timeout: 3000,
    })
    return response.status === 200
  } catch (error) {
    return false
  }
}
