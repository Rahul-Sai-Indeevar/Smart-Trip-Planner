"use client";

import { motion, useReducedMotion } from "framer-motion";

import { cn } from "@/lib/utils";

const NODES = [
  { name: "Hyderabad", x: 48, y: 162, labelX: 14, labelY: 186, width: 84, color: "var(--accent)" },
  { name: "Chennai", x: 286, y: 128, labelX: 254, labelY: 74, width: 66, color: "var(--sage)" },
  { name: "Ooty", x: 206, y: 190, labelX: 180, labelY: 206, width: 48, color: "var(--sage)" },
  { name: "Port Blair", x: 478, y: 96, labelX: 426, labelY: 52, width: 82, color: "var(--gold)" },
] as const;

export function RouteConstellation({ className }: { className?: string }) {
  const reduceMotion = useReducedMotion();
  const draw = {
    hidden: { pathLength: 0, opacity: 0 },
    visible: {
      pathLength: 1,
      opacity: 1,
      transition: { duration: reduceMotion ? 0.01 : 2.2, ease: "easeInOut" as const },
    },
  };

  return (
    <div
      className={cn(
        "relative h-full w-full overflow-hidden rounded-2xl border border-line bg-surface-2/60",
        className,
      )}
      role="img"
      aria-label="Animated route from Hyderabad to Chennai and Port Blair, with a rail branch to Ooty."
    >
      <div className="paper-noise absolute inset-0 opacity-50" />
      <div className="absolute -left-10 -top-14 h-40 w-40 rounded-full bg-accent/20 blur-3xl" />
      <div className="absolute -bottom-16 right-0 h-44 w-44 rounded-full bg-sage/25 blur-3xl" />

      <svg
        viewBox="0 0 520 240"
        className="relative h-full w-full"
        preserveAspectRatio="xMidYMid meet"
      >
        <path
          d="M48 162 C 120 120, 200 98, 286 128"
          fill="none"
          stroke="var(--line)"
          strokeWidth="1"
          strokeDasharray="3 7"
        />
        <path
          d="M286 128 C 350 110, 415 72, 478 96"
          fill="none"
          stroke="var(--line)"
          strokeWidth="1"
          strokeDasharray="3 7"
        />

        <motion.path
          d="M48 162 C 98 130, 150 108, 206 190"
          fill="none"
          stroke="var(--sage)"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeDasharray="2 8"
          variants={draw}
          initial="hidden"
          animate="visible"
        />
        <motion.path
          d="M48 162 C 120 122, 208 96, 286 128"
          fill="none"
          stroke="var(--accent)"
          strokeWidth="3"
          strokeLinecap="round"
          variants={draw}
          initial="hidden"
          animate="visible"
          transition={{ duration: reduceMotion ? 0.01 : 1.7, ease: "easeInOut", delay: 0.15 }}
        />
        <motion.path
          d="M286 128 C 344 114, 418 70, 478 96"
          fill="none"
          stroke="var(--gold)"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray="10 7"
          variants={draw}
          initial="hidden"
          animate="visible"
          transition={{ duration: reduceMotion ? 0.01 : 1.4, ease: "easeInOut", delay: 0.85 }}
        />

        <text
          x="142"
          y="118"
          fill="var(--muted)"
          fontSize="8.5"
          fontFamily="var(--font-mono)"
          letterSpacing="0.12em"
        >
          TRAIN
        </text>
        <text
          x="372"
          y="82"
          fill="var(--muted)"
          fontSize="8.5"
          fontFamily="var(--font-mono)"
          letterSpacing="0.12em"
        >
          FLIGHT + FERRY
        </text>

        {NODES.map((node, index) => (
          <g key={node.name}>
            {!reduceMotion ? (
              <motion.circle
                cx={node.x}
                cy={node.y}
                r="10"
                fill="none"
                stroke={node.color}
                strokeWidth="1.2"
                initial={{ scale: 0.6, opacity: 0 }}
                animate={{ scale: [0.8, 1.8, 0.8], opacity: [0.5, 0, 0.5] }}
                transition={{
                  duration: 3,
                  repeat: Infinity,
                  delay: index * 0.45,
                  ease: "easeInOut",
                }}
                style={{ transformOrigin: `${node.x}px ${node.y}px` }}
              />
            ) : null}
            <motion.circle
              cx={node.x}
              cy={node.y}
              r="6"
              fill="var(--surface)"
              stroke={node.color}
              strokeWidth="3"
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{
                duration: reduceMotion ? 0.01 : 0.35,
                delay: reduceMotion ? 0 : 0.2 + index * 0.35,
              }}
              style={{ transformOrigin: `${node.x}px ${node.y}px` }}
            />
            <rect
              x={node.labelX}
              y={node.labelY}
              width={node.width}
              height="20"
              rx="10"
              fill="var(--surface)"
              stroke="var(--line)"
              strokeWidth="1"
            />
            <text
              x={node.labelX + node.width / 2}
              y={node.labelY + 13.5}
              textAnchor="middle"
              fill="var(--foreground)"
              fontSize="9.5"
              fontWeight="700"
              fontFamily="var(--font-sans)"
            >
              {node.name}
            </text>
          </g>
        ))}
      </svg>

      <div className="absolute bottom-3 left-3 inline-flex items-center gap-1.5 rounded-full border border-line bg-surface/85 px-2.5 py-1 font-mono text-[9px] uppercase tracking-[0.14em] text-muted backdrop-blur">
        <span className="h-1.5 w-1.5 rounded-full bg-sage" />
        live route graph
      </div>
    </div>
  );
}
