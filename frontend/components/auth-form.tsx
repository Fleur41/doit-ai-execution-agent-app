"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { USER_KEY } from "@/hooks/use-user";
import { errorMessage, signIn } from "@/lib/api";

const base = { email: z.email("Enter a valid email address.") };
const loginSchema = z.object({
  ...base,
  full_name: z.string().optional(),
  password: z.string().min(1, "Enter your password."),
});
const registerSchema = z.object({
  ...base,
  full_name: z.string().trim().min(1, "Enter your name.").max(100),
  password: z.string().min(10, "Use at least 10 characters.").max(128),
});
type Values = z.infer<typeof loginSchema>;

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const isRegister = mode === "register";
  const router = useRouter();
  const client = useQueryClient();
  const { register, handleSubmit, setError, formState } = useForm<Values>({
    resolver: zodResolver(isRegister ? registerSchema : loginSchema),
  });
  const { errors, isSubmitting } = formState;

  const onSubmit = handleSubmit(async ({ email, password, full_name }) => {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    try {
      const user = await signIn(
        isRegister ? "/auth/register" : "/auth/login",
        isRegister ? { email, password, full_name, timezone } : { email, password },
      );
      client.setQueryData(USER_KEY, user);
      router.replace(user.preferences.onboarded ? "/dashboard" : "/dashboard");
    } catch (e) {
      setError("root", { message: errorMessage(e) });
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{isRegister ? "Create your account" : "Welcome back"}</h1>
        <p className="mt-1 text-muted-foreground">
          {isRegister ? "Your first plan is about a minute away." : "Sign in to pick up where you left off."}
        </p>
      </div>
      {isRegister && (
        <Field id="full_name" label="Name" error={errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" className="h-11" {...register("full_name")} />
        </Field>
      )}
      <Field id="email" label="Email" error={errors.email?.message}>
        <Input id="email" type="email" autoComplete="email" className="h-11" {...register("email")} />
      </Field>
      <Field
        id="password"
        label="Password"
        error={errors.password?.message}
        hint={isRegister ? "At least 10 characters." : undefined}
      >
        <Input
          id="password"
          type="password"
          autoComplete={isRegister ? "new-password" : "current-password"}
          className="h-11"
          {...register("password")}
        />
      </Field>
      {errors.root && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {errors.root.message}
        </p>
      )}
      <Button type="submit" className="h-11" disabled={isSubmitting}>
        {isSubmitting ? "One moment…" : isRegister ? "Create account" : "Sign in"}
      </Button>
      <p className="text-center text-sm text-muted-foreground">
        {isRegister ? "Already have an account? " : "New to DOIT? "}
        <Link href={isRegister ? "/login" : "/register"} className="font-medium text-primary hover:underline">
          {isRegister ? "Sign in" : "Create an account"}
        </Link>
      </p>
    </form>
  );
}
