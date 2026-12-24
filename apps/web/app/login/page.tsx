import type { Metadata } from "next";
import { LoginForm } from "@/components/login-form";
import { ThemeToggle } from "@/components/theme-toggle";
import { Wordmark } from "@/components/wordmark";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="grid min-h-full md:grid-cols-[1.2fr_1fr]">
      <section className="flex flex-col justify-between gap-12 p-6 md:p-12">
        <div className="flex items-center justify-between">
          <Wordmark className="text-xl" />
          <ThemeToggle />
        </div>
        <p className="font-read max-w-[17ch] text-4xl leading-[1.18] md:text-6xl">
          Every answer <mark className="bg-transparent bg-[linear-gradient(transparent_22%,var(--mark)_22%_90%,transparent_90%)] text-ink">opens the page</mark> it came from.
        </p>
        <p className="max-w-[46ch] text-soft">
          Your documents and the model that reads them stay on this computer.
        </p>
      </section>
      <section className="flex items-center border-line bg-sheet p-6 max-md:border-t md:border-l md:p-12">
        <LoginForm />
      </section>
    </main>
  );
}
