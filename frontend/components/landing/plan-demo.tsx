"use client";

import { motion } from "framer-motion";
import { Coffee } from "lucide-react";

const BLOCKS = [
  { time: "2:00", title: "Update CV", minutes: 45, tone: "bg-chart-1" },
  { time: "2:45", title: "Break", minutes: 10, tone: "" },
  { time: "2:55", title: "Practise interview questions", minutes: 60, tone: "bg-chart-4" },
  { time: "3:55", title: "Break", minutes: 10, tone: "" },
  { time: "4:05", title: "Python: functions and classes", minutes: 50, tone: "bg-chart-2" },
];

/** An illustration of the product, labelled as an example. */
export function PlanDemo() {
  return (
    <figure className="panel relative p-5 sm:p-7">
      <div className="orb absolute -top-10 -right-3 size-28 rounded-full sm:-right-8" aria-hidden />
      <figcaption className="text-sm text-muted-foreground">For example, you say</figcaption>
      <p className="mt-1 max-w-[80%] text-lg text-pretty">
        “I have three hours. Prepare me for an interview, update my CV and learn Python.”
      </p>
      <ol className="mt-6 grid gap-2">
        {BLOCKS.map((b, i) => (
          <motion.li
            key={b.time}
            initial={{ opacity: 0, x: 16 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.3 + i * 0.14, type: "spring", stiffness: 220, damping: 26 }}
            className="flex items-center gap-4"
          >
            <span className="w-10 text-right font-mono text-sm text-muted-foreground">{b.time}</span>
            {b.tone ? (
              <span className="flex flex-1 items-center gap-3 rounded-xl bg-secondary px-4 py-3">
                <span className={`h-6 w-1 rounded-full ${b.tone}`} />
                <span className="flex-1 font-medium">{b.title}</span>
                <span className="text-sm text-muted-foreground">{b.minutes} min</span>
              </span>
            ) : (
              <span className="flex items-center gap-2 px-4 text-sm text-muted-foreground">
                <Coffee className="size-4" /> {b.minutes} min break
              </span>
            )}
          </motion.li>
        ))}
      </ol>
    </figure>
  );
}
