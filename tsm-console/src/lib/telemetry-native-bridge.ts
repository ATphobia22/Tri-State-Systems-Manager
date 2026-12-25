import { Capacitor, registerPlugin } from '@capacitor/core';
import type { TelemetrySearchRequest, TelemetrySearchResponse } from './telemetry-api';

type TSMDataFabricNativePlugin = {
  searchTelemetry(options: TelemetrySearchRequest): Promise<TelemetrySearchResponse>;
};

const TSMDataFabric = registerPlugin<TSMDataFabricNativePlugin>('TSMDataFabric');

/**
 * Uses the native Capacitor Swift transport on iOS. Web/PWA clients should use
 * searchTelemetry() from telemetry-api.ts. This is not a React Native JSI API.
 */
export function isTelemetryNativeAvailable(): boolean {
  return Capacitor.isNativePlatform() && Capacitor.isPluginAvailable('TSMDataFabric');
}

export async function searchTelemetryNative(
  request: TelemetrySearchRequest,
): Promise<TelemetrySearchResponse> {
  if (!Capacitor.isNativePlatform() || !Capacitor.isPluginAvailable('TSMDataFabric')) {
    throw new Error('TSMDataFabric native telemetry plugin is unavailable on this platform');
  }
  return TSMDataFabric.searchTelemetry(request);
}
