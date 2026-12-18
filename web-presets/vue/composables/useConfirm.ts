import { reactive } from 'vue';

export interface ConfirmDialogOptions {
  title?: string;
  message: string;
  danger?: boolean;
  confirmText?: string;
  cancelText?: string;
}

export interface ConfirmState {
  open: boolean;
  title: string;
  message: string;
  danger: boolean;
  confirmText: string;
  cancelText: string;
}

const confirmState = reactive<ConfirmState>({
  open: false,
  title: '请确认',
  message: '',
  danger: false,
  confirmText: '确认',
  cancelText: '取消'
});

let resolver: ((value: boolean) => void) | null = null;
let trigger: HTMLElement | null = null;

function normalizeOptions(
  input: string | ConfirmDialogOptions,
  extraOptions: Partial<ConfirmDialogOptions> = {}
): ConfirmDialogOptions {
  return typeof input === 'string' ? { message: input, ...extraOptions } : input;
}

export function confirmDialog(
  input: string | ConfirmDialogOptions,
  extraOptions: Partial<ConfirmDialogOptions> = {}
): Promise<boolean> {
  const options = normalizeOptions(input, extraOptions);

  // 单例宿主一次只展示一个确认框；若异常重入，先把旧 Promise 按取消结算。
  if (confirmState.open && resolver) {
    const previousResolver = resolver;
    resolver = null;
    previousResolver(false);
  }

  trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  confirmState.open = true;
  confirmState.title = options.title ?? '请确认';
  confirmState.message = options.message;
  confirmState.danger = options.danger ?? false;
  confirmState.confirmText = options.confirmText ?? '确认';
  confirmState.cancelText = options.cancelText ?? '取消';

  return new Promise<boolean>((resolve) => {
    resolver = resolve;
  });
}

export function resolveConfirm(value: boolean): void {
  if (!confirmState.open) return;

  confirmState.open = false;
  const currentResolver = resolver;
  resolver = null;
  currentResolver?.(value);
}

export function getConfirmTrigger(): HTMLElement | null {
  return trigger;
}

export { confirmState };
