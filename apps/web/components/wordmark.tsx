/** The "x" is struck with the highlighter, the same mark a citation leaves on a page. */
export function Wordmark({ className = "text-lg" }: { className?: string }) {
  return (
    <span className={`${className} font-bold tracking-tight`}>
      ne<span className="bg-mark px-[0.08em]">x</span>us
    </span>
  );
}
