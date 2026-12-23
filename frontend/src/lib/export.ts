import type { TripPlanResponse, TripRequest } from "@/lib/types";

interface TripExportInput {
  title?: string;
  request: TripRequest;
  plan: TripPlanResponse;
  selectedOptionId?: string | null;
  startDate?: string | null;
}

function slugify(value: string): string {
  return (
    value
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60) || "smart-trip"
  );
}

export function downloadTripJson({
  title,
  request,
  plan,
  selectedOptionId,
  startDate,
}: TripExportInput): void {
  if (typeof window === "undefined") return;
  const payload = {
    exported_at: new Date().toISOString(),
    title: title ?? `${request.source} trip`,
    request,
    selected_option_id: selectedOptionId ?? plan.recommended_option_id,
    start_date: startDate || null,
    plan,
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${slugify(title ?? `${request.source}-trip`)}.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function copyText(value: string): Promise<boolean> {
  if (typeof navigator === "undefined") return false;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch {
    // Fall through to the textarea fallback below.
  }
  try {
    const textarea = document.createElement("textarea");
    textarea.value = value;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    const copied = document.execCommand("copy");
    textarea.remove();
    return copied;
  } catch {
    return false;
  }
}
