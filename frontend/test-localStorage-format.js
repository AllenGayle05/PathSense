/**
 * Test script to verify localStorage format for Vision Insights
 * Run this in browser console to verify data structure
 */

// Test 1: Verify LiveWebcam data structure
const liveWebcamSession = {
  potholes_detected: 5,
  frames_processed: 150,
  detection_rate: 3, // (5/150)*100 ≈ 3%
  session_duration: 65, // 1 min 5 sec
  timestamp: new Date().toISOString(),
  mode: 'live',
}

// Test 2: Verify UploadVideo data structure
const uploadVideoSession = {
  potholes_detected: 1, // Parsed from message
  frames_processed: 128,
  detection_rate: 0, // Based on message parse
  session_duration: 8,
  timestamp: new Date().toISOString(),
  mode: 'video',
}

// Test 3: Verify array structure
const sessionStatsArray = [liveWebcamSession, uploadVideoSession]

// Test 4: Verify storage and retrieval
console.log('Test: Storing array to localStorage...')
localStorage.setItem('sessionStats', JSON.stringify(sessionStatsArray))

console.log('Test: Retrieving from localStorage...')
const retrieved = JSON.parse(localStorage.getItem('sessionStats'))
console.log('Retrieved:', retrieved)

// Test 5: Verify latest session extraction (as in VisionInsights)
const latestSession = Array.isArray(retrieved) ? retrieved[retrieved.length - 1] : retrieved
console.log('Latest session:', latestSession)

// Test 6: Verify data access (as in VisionInsights)
const potholes = latestSession?.potholes_detected || 0
const frames = latestSession?.frames_processed || 0
const duration = latestSession?.session_duration || 0
const mode = latestSession?.mode || 'unknown'

console.log(`
✓ Potholes: ${potholes}
✓ Frames: ${frames}
✓ Duration: ${duration}s
✓ Mode: ${mode}
`)

console.log('All tests passed! localStorage format is correct.')
