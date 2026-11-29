/**
 * Small accessible 3-dot menu for the talent box.
 *
 * The trigger is a real button with `aria-haspopup="menu"`; opening moves
 * focus to the first item, arrow keys cycle, Escape closes and returns focus
 * to the trigger, and a pointer down outside closes it. Radio items expose
 * their state through `aria-checked`, so read-only contexts can disable them
 * without losing the current selection.
 */

import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

export interface ContextMenuAction {
  id: string;
  label: string;
  onSelect: () => void;
  /** `radio` renders `menuitemradio` and honours `checked`. */
  kind?: "action" | "radio";
  checked?: boolean;
  disabled?: boolean;
}

export interface ContextMenuProps {
  /** Accessible name for both the trigger and the menu. */
  label: string;
  actions: readonly ContextMenuAction[];
  className?: string;
}

function enabledItems(menu: HTMLElement | null): HTMLButtonElement[] {
  if (!menu) return [];
  return Array.from(
    menu.querySelectorAll<HTMLButtonElement>(
      '[role^="menuitem"]:not(:disabled)',
    ),
  );
}

export function ContextMenu({ label, actions, className }: ContextMenuProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return undefined;

    enabledItems(menuRef.current)[0]?.focus();

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (!target) return;
      if (menuRef.current?.contains(target)) return;
      if (triggerRef.current?.contains(target)) return;
      setOpen(false);
    };

    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  if (actions.length === 0) return null;

  const close = (returnFocus: boolean) => {
    setOpen(false);
    if (returnFocus) triggerRef.current?.focus();
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const items = enabledItems(menuRef.current);
    if (items.length === 0) return;

    const activeIndex = items.indexOf(
      document.activeElement as HTMLButtonElement,
    );

    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        items[(activeIndex + 1) % items.length]?.focus();
        break;
      case "ArrowUp":
        event.preventDefault();
        items[(activeIndex - 1 + items.length) % items.length]?.focus();
        break;
      case "Home":
        event.preventDefault();
        items[0]?.focus();
        break;
      case "End":
        event.preventDefault();
        items[items.length - 1]?.focus();
        break;
      case "Escape":
        event.preventDefault();
        close(true);
        break;
      case "Tab":
        setOpen(false);
        break;
      default:
        break;
    }
  };

  return (
    <span className={className ? `context-menu ${className}` : "context-menu"}>
      <button
        ref={triggerRef}
        type="button"
        className="context-menu__trigger"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span aria-hidden="true">⋯</span>
      </button>

      {open ? (
        <div
          ref={menuRef}
          id={menuId}
          className="context-menu__menu"
          role="menu"
          aria-label={label}
          onKeyDown={onMenuKeyDown}
        >
          {actions.map((action) => {
            const radio = action.kind === "radio";
            return (
              <button
                key={action.id}
                type="button"
                className="context-menu__item"
                role={radio ? "menuitemradio" : "menuitem"}
                aria-checked={radio ? action.checked === true : undefined}
                disabled={action.disabled}
                onClick={() => {
                  action.onSelect();
                  close(true);
                }}
              >
                {action.label}
              </button>
            );
          })}
        </div>
      ) : null}
    </span>
  );
}
