"use client";

import { Check, MapPin, X } from "lucide-react";
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import type { LocationCard } from "@/lib/types";
import { cn } from "@/lib/utils";

interface LocationPickerProps {
  locations: LocationCard[];
  value: string;
  onChange: (value: string) => void;
  onSelect?: (name: string) => void;
  placeholder: string;
  ariaLabel: string;
  exclude?: string[];
  disabled?: boolean;
  className?: string;
  inputClassName?: string;
}

export function LocationPicker({
  locations,
  value,
  onChange,
  onSelect,
  placeholder,
  ariaLabel,
  exclude = [],
  disabled = false,
  className,
  inputClassName,
}: LocationPickerProps) {
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  const excludeSet = useMemo(() => new Set(exclude), [exclude]);

  const candidates = useMemo(() => {
    const query = value.trim().toLowerCase();
    const filtered = locations.filter((location) => {
      if (excludeSet.has(location.name)) return false;
      if (!query) return true;
      return (
        location.name.toLowerCase().includes(query) ||
        (location.state ?? "").toLowerCase().includes(query)
      );
    });
    if (query) {
      const exactIndex = filtered.findIndex(
        (location) => location.name.toLowerCase() === query,
      );
      if (exactIndex > 0) {
        return [
          filtered[exactIndex],
          ...filtered.slice(0, exactIndex),
          ...filtered.slice(exactIndex + 1),
        ];
      }
    }
    return filtered;
  }, [excludeSet, locations, value]);

  const choose = (name: string) => {
    onChange(name);
    onSelect?.(name);
    setOpen(false);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" && open && candidates.length > 0) {
      event.preventDefault();
      choose(candidates[0].name);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  const showMenu = open && !disabled;
  const hasQuery = value.trim().length > 0;

  useEffect(() => {
    if (!showMenu) return;
    const closeOnOutsidePress = (event: Event) => {
      const target = event.target;
      if (target instanceof Node && !rootRef.current?.contains(target)) {
        setOpen(false);
      }
    };
    const closeOnEscape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutsidePress);
    document.addEventListener("touchstart", closeOnOutsidePress, { passive: true });
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsidePress);
      document.removeEventListener("touchstart", closeOnOutsidePress);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [showMenu]);

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <MapPin
        className="pointer-events-none absolute left-3.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-muted"
        aria-hidden="true"
      />
      <input
        type="text"
        role="combobox"
        aria-label={ariaLabel}
        aria-expanded={showMenu}
        aria-controls={listId}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        disabled={disabled}
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        className={cn("field-input !pl-10 !pr-9", inputClassName)}
      />
      {value ? (
        <button
          type="button"
          aria-label={`Clear ${ariaLabel.toLowerCase()}`}
          disabled={disabled}
          onClick={() => {
            onChange("");
            setOpen(true);
          }}
          className="absolute right-2.5 top-1/2 z-10 grid h-6 w-6 -translate-y-1/2 place-items-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-foreground disabled:opacity-40"
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      ) : null}

      {showMenu ? (
        <div
          id={listId}
          role="listbox"
          aria-label={`${ariaLabel} suggestions`}
          className="scroll-slim absolute left-0 right-0 top-full z-50 mt-2 max-h-72 overflow-y-auto overscroll-contain rounded-2xl border border-line bg-surface p-1.5 shadow-[0_24px_50px_-18px_rgb(var(--shadow-color)/0.45)]"
        >
          {candidates.length > 0 ? (
            candidates.map((location) => {
              const selected = location.name === value;
              return (
                <button
                  key={location.slug}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => choose(location.name)}
                  className={cn(
                    "flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left text-sm transition-colors",
                    selected
                      ? "bg-sage-soft text-foreground"
                      : "hover:bg-surface-2",
                  )}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">
                      {location.name}
                    </span>
                    <span className="block truncate font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
                      {location.state ?? "India"}
                    </span>
                  </span>
                  {selected ? (
                    <Check className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
                  ) : null}
                </button>
              );
            })
          ) : (
            <p className="px-3 py-3 text-xs leading-relaxed text-muted">
              {hasQuery
                ? `No catalogue city matches “${value.trim()}”. Try a nearby hub or clear the field.`
                : "No cities left to add."}
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}
