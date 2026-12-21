import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { Lifecycle, Readout } from './components'
import { clock, seconds } from './format'
import { InterventionDetails, PredictionDetails } from '../features/shared'
import { intervention, prediction } from '../api/contracts'

afterEach(cleanup)
const correlation = { request_id: 'request', machine_id: 'fixture', sample_id: 'sample', generation: 'gen', state_revision: 2, simulation_time: 2 }
it('distinguishes unavailable torque from true zero and shows lifecycle labels', () => {
  render(<><dl><Readout label="Torque" data={null} unit="N·m" /><Readout label="Speed" data={0} unit="RPM" /></dl><Lifecycle status="STOPPING" /></>)
  expect(screen.getByText('unavailable')).toBeTruthy()
  expect(screen.getByText('0')).toBeTruthy()
  expect(screen.getByText('Stopping')).toBeTruthy()
})
it('labels fixture provenance and age on a valid prediction', () => {
  const record = prediction.parse({
    prediction: { schema_version: '1.0.0', correlation, prediction_valid: true, predicted_class: 'normal', model_score: .34,
      anomaly_detected: false, anomaly_score: null, risk_level: 'low', contributing_features: ['torque'], model_version: 'fixture', intervention: null },
    disposition: 'accepted', provenance: 'test_fixture', compatibility_warnings: [], intervention: null,
  })
  render(<PredictionDetails record={record} now={3} />)
  expect(screen.getByText('Test fixture')).toBeTruthy()
  expect(screen.getByText('Previous sample')).toBeTruthy()
  expect(screen.getByText('AI4I classification score')).toBeTruthy()
})
it('displays actual intervention outcome and its absent applied state', () => {
  const record = intervention.parse({
    correlation, model_version: 'fixture', provenance: 'test_fixture', authorized: false,
    command: { command_id: 'command', command: 'REDUCE_LOAD', issued_at: 2, expires_at: 3, parameters: { target_load: .3 } },
    outcome: 'rejected', reason: 'outside_control_envelope', applied_state: null,
  })
  render(<InterventionDetails record={record} />)
  expect(screen.getByText('Rejected')).toBeTruthy()
  expect(screen.getByText('Outside control envelope')).toBeTruthy()
  expect(screen.getByText('No applied state recorded.')).toBeTruthy()
  expect(screen.queryByText('Executed')).toBeNull()
})
it('formats elapsed simulation time without using wall-clock dates', () => {
  expect(clock(3661.5)).toBe('01:01:01')
  expect(clock(0)).toBe('00:00:00')
  expect(clock(undefined)).toBe('—')
  expect(seconds(.25)).toBe('0.25 s')
})
