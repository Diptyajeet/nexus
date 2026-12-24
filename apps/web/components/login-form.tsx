"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";

export function LoginForm() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api(`/auth/${mode}`, { json: { email: form.get("email"), password: form.get("password") } });
      router.replace("/");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Something went wrong.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-sm space-y-5">
      <h1 className="text-2xl font-semibold tracking-tight">{signup ? "Create your account" : "Sign in"}</h1>
      <label className="block space-y-1.5">
        <span className="font-medium">Email</span>
        <Input name="email" type="email" autoComplete="email" required />
      </label>
      <label className="block space-y-1.5">
        <span className="font-medium">Password</span>
        <Input
          name="password"
          type="password"
          autoComplete={signup ? "new-password" : "current-password"}
          minLength={10}
          aria-describedby="password-help"
          required
        />
        <span id="password-help" className="block text-sm text-soft">
          At least 10 characters
        </span>
      </label>
      <p role="alert" className="text-bad empty:hidden">
        {error}
      </p>
      <Button type="submit" disabled={busy} className="h-11 w-full">
        {signup ? "Create account" : "Sign in"}
      </Button>
      <Button
        variant="ghost"
        className="w-full"
        onClick={() => {
          setMode(signup ? "login" : "signup");
          setError("");
        }}
      >
        {signup ? "I already have an account" : "Create an account"}
      </Button>
    </form>
  );
}
