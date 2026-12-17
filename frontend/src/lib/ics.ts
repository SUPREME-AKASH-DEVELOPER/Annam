import type { Pickup } from "./types";

function stamp(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}T` +
    `${pad(d.getHours())}${pad(d.getMinutes())}00`;
}

function utcStamp(date: Date): string {
  return date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

function esc(value: string): string {
  return value.replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
}

function fold(line: string): string {
  if (line.length <= 74) return line;
  const parts: string[] = [];
  let rest = line;
  parts.push(rest.slice(0, 74));
  rest = rest.slice(74);
  while (rest.length) {
    parts.push(" " + rest.slice(0, 73));
    rest = rest.slice(73);
  }
  return parts.join("\r\n");
}

export function pickupsToIcs(pickups: Pickup[], isNgo: boolean): string {
  const now = utcStamp(new Date());
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Annam//Food rescue pickups//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
  ];
  for (const pickup of pickups) {
    const other = isNgo ? pickup.donor_name : pickup.recipient_name;
    const title = `Annam pickup: ${pickup.listing_title ?? "surplus food"}`;
    const description = [
      isNgo ? `Collect from ${other ?? "the donor"}.` : `${other ?? "A kitchen"} is collecting.`,
      `Status: ${pickup.status.replace("_", " ")}.`,
      `Pickup #${pickup.id} on Annam.`,
    ].join(" ");
    lines.push(
      "BEGIN:VEVENT",
      `UID:annam-pickup-${pickup.id}@annam.in`,
      `DTSTAMP:${now}`,
      `DTSTART:${stamp(pickup.scheduled_start)}`,
      `DTEND:${stamp(pickup.scheduled_end)}`,
      fold(`SUMMARY:${esc(title)}`),
      fold(`DESCRIPTION:${esc(description)}`),
      ...(pickup.pickup_address ? [fold(`LOCATION:${esc(pickup.pickup_address)}`)] : []),
      pickup.status === "cancelled" ? "STATUS:CANCELLED" : "STATUS:CONFIRMED",
      "BEGIN:VALARM",
      "TRIGGER:-PT30M",
      "ACTION:DISPLAY",
      fold(`DESCRIPTION:${esc(title)}`),
      "END:VALARM",
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  return lines.join("\r\n") + "\r\n";
}

export function downloadIcs(pickups: Pickup[], isNgo: boolean, filename: string) {
  const blob = new Blob([pickupsToIcs(pickups, isNgo)], { type: "text/calendar;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
