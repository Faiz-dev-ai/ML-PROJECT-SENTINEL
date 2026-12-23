import type { APIRequestContext } from '@playwright/test'

export async function generationHeader(request: APIRequestContext, origin: string) {
  const response = await request.get(origin + '/api/v1/scheduler')
  if (!response.ok()) throw new Error('Could not read the simulation generation')
  return { 'X-Simulation-Generation': (await response.json()).generation as string }
}
