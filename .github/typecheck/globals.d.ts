// Описания для проверки типов страницы (tsc --checkJs). Только типы — в браузер не попадает.

interface Window {
  /** supabase-js v2 с CDN (<script src=".../@supabase/supabase-js@2">) */
  supabase: any;
}

interface Navigator {
  /** Safari на iOS: страница открыта с главного экрана */
  standalone?: boolean;
}

// Страница работает с DOM без приведения типов: querySelectorAll(...) даёт Element,
// e.target — EventTarget, а код читает у них поля полей ввода. Разрешаем эти поля,
// чтобы tsc искал настоящие ошибки (опечатки в именах, неверные аргументы,
// необъявленные переменные), а не требовал приведений в каждой строке.
interface Element {
  dataset: DOMStringMap;
  value: any;
  checked: boolean;
  type: string;
  selectionStart: number | null;
  selectionEnd: number | null;
  setSelectionRange(start: number | null, end: number | null): void;
}

interface EventTarget {
  value: any;
  checked: boolean;
}
