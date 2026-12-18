<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { confirmState, getConfirmTrigger, resolveConfirm } from '../composables/useConfirm';

const dialogRef = ref(null);
const cancelButtonRef = ref(null);
const confirmButtonRef = ref(null);

let previousBodyOverflow = '';

function cancel() {
  resolveConfirm(false);
}

function confirm() {
  resolveConfirm(true);
}

function handleKeydown(event) {
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    cancel();
    return;
  }

  if (event.key !== 'Tab') return;

  const buttons = [cancelButtonRef.value, confirmButtonRef.value].filter(Boolean);
  if (buttons.length === 0) return;

  event.preventDefault();
  const active = document.activeElement;
  const currentIndex = buttons.findIndex((button) => button === active);
  let nextIndex;

  if (event.shiftKey) {
    nextIndex = currentIndex <= 0 ? buttons.length - 1 : currentIndex - 1;
  } else {
    nextIndex = currentIndex === -1 || currentIndex === buttons.length - 1 ? 0 : currentIndex + 1;
  }

  buttons[nextIndex]?.focus();
}

watch(
  () => confirmState.open,
  async (open) => {
    if (open) {
      previousBodyOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      await nextTick();
      const initialButton = confirmState.danger ? cancelButtonRef.value : confirmButtonRef.value;
      initialButton?.focus();
      return;
    }

    document.body.style.overflow = previousBodyOverflow;
    queueMicrotask(() => {
      const trigger = getConfirmTrigger();
      if (trigger?.isConnected) trigger.focus();
    });
  }
);

onBeforeUnmount(() => {
  document.body.style.overflow = previousBodyOverflow;
});
</script>

<template>
  <Teleport to="body">
    <div
      v-if="confirmState.open"
      class="fixed inset-0 z-[3000] flex items-center justify-center bg-slate-950/50 p-4"
      data-confirm-overlay
      @mousedown.self.prevent="cancel"
    >
      <div
        ref="dialogRef"
        class="w-full max-w-md rounded-2xl bg-white p-5 text-slate-900 shadow-2xl outline-none dark:bg-slate-900 dark:text-slate-100"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="bili-confirm-title"
        aria-describedby="bili-confirm-message"
        tabindex="-1"
        @keydown="handleKeydown"
      >
        <h2 id="bili-confirm-title" class="m-0 text-lg leading-7 font-semibold">
          {{ confirmState.title }}
        </h2>
        <p
          id="bili-confirm-message"
          class="mt-3 mb-0 text-sm leading-6 whitespace-pre-line text-slate-600 dark:text-slate-300"
        >
          {{ confirmState.message }}
        </p>
        <div class="mt-6 flex justify-end gap-3">
          <button
            ref="cancelButtonRef"
            type="button"
            class="inline-flex min-h-10 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            data-confirm-cancel
            @click="cancel"
          >
            {{ confirmState.cancelText }}
          </button>
          <button
            ref="confirmButtonRef"
            type="button"
            :class="
              confirmState.danger
                ? 'bg-red-600 text-white hover:bg-red-700 focus-visible:outline-red-500'
                : 'bg-sky-600 text-white hover:bg-sky-700 focus-visible:outline-sky-500'
            "
            class="inline-flex min-h-10 items-center justify-center rounded-lg px-4 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2"
            data-confirm-ok
            @click="confirm"
          >
            {{ confirmState.confirmText }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
