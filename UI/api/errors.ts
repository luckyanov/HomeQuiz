export interface ApiErrorEvent {
  message: string;
  isNetworkError: boolean;
  status?: number;
  raw?: any;
  dbUnavailable?: boolean;
}

type Listener = (event: ApiErrorEvent) => void;

const listeners = new Set<Listener>();

export function subscribeToApiErrors(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function emitApiError(event: ApiErrorEvent): void {
  for (const listener of listeners) {
    listener(event);
  }
}
