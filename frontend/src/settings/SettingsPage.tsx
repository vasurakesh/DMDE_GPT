import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useState } from "react";

import { api, errorText, type Schema } from "@/api/client";
import { PasswordForm } from "@/auth/PasswordForm";
import { useCan, useMe } from "@/auth/session";
import { REASONING_CHOICES } from "@/chat/Composer";
import { useAvailableModels } from "@/chat/queries";
import { Button } from "@/ui/Button";
import { Field, inputClass, SelectField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

function Section({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <section className="grid gap-4 border-t py-7 md:grid-cols-[14rem_1fr] md:gap-8">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="text-muted mt-1">{text}</p>
      </div>
      <div>{children}</div>
    </section>
  );
}

export function SettingsPage() {
  const toast = useToast();
  const can = useCan();
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <h1 className="mb-6 text-xl font-semibold">Settings</h1>
      {can("chat.use") && (
        <Section title="Answers" text="Applies to every new answer.">
          <PreferencesForm />
        </Section>
      )}
      <Section title="Password" text="Changing it signs out your other browsers.">
        <PasswordForm onDone={() => toast("Your password was changed.")} />
      </Section>
      <Section title="Signed-in browsers" text="Sign out the others if you do not recognize one.">
        <Sessions />
      </Section>
    </div>
  );
}

function PreferencesForm() {
  const { preferences } = useMe();
  const client = useQueryClient();
  const toast = useToast();
  const models = useAvailableModels();
  const [form, setForm] = useState(preferences);
  const save = useMutation({
    mutationFn: () => api<Schema["Preferences"]>("me/preferences", "PUT", form),
    onSuccess: () => {
      toast("Saved.");
      return client.invalidateQueries({ queryKey: ["session"] });
    },
    onError: (error) => toast(errorText(error), true),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate();
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label="Your instructions" hint="For example your field of work, or how long answers should be.">
        {(props) => (
          <textarea
            {...props}
            rows={5}
            maxLength={4000}
            className={inputClass}
            value={form.custom_instructions}
            onChange={(e) => setForm({ ...form, custom_instructions: e.target.value })}
          />
        )}
      </Field>
      <SelectField
        label="Model"
        value={form.default_model ?? ""}
        onChange={(e) => setForm({ ...form, default_model: e.target.value || null })}
      >
        <option value="">The organization's default</option>
        {models.data?.map((model) => (
          <option key={model.id} value={model.id}>
            {model.display_name}
          </option>
        ))}
      </SelectField>
      <SelectField
        label="Reasoning"
        value={form.reasoning_level}
        onChange={(e) => setForm({ ...form, reasoning_level: e.target.value as Schema["ReasoningChoiceEnum"] })}
      >
        {REASONING_CHOICES.map((choice) => (
          <option key={choice.value} value={choice.value}>
            {choice.label}: {choice.description.toLowerCase()}
          </option>
        ))}
      </SelectField>
      <Button type="submit" variant="primary" busy={save.isPending}>
        Save
      </Button>
    </form>
  );
}

function Sessions() {
  const client = useQueryClient();
  const toast = useToast();
  const query = useQuery({
    queryKey: ["my-sessions"],
    queryFn: () => api<Schema["UserSession"][]>("me/sessions"),
  });
  const end = useMutation({
    mutationFn: () => api("me/sessions", "DELETE"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["my-sessions"] }),
    onError: (error) => toast(errorText(error), true),
  });
  return (
    <QueryState query={query}>
      {(sessions) => (
        <>
          <ul className="mb-4 divide-y rounded-xl border">
            {sessions.map((session) => (
              <li key={session.id} className="px-3 py-2.5">
                <p className="truncate" title={session.user_agent}>
                  {session.user_agent || "Unknown browser"}
                </p>
                <p className="text-muted text-[13px]">
                  {session.ip_address}, {session.is_current ? "this browser" : formatDateTime(session.last_seen_at)}
                </p>
              </li>
            ))}
          </ul>
          {sessions.length > 1 && (
            <Button busy={end.isPending} onClick={() => end.mutate()}>
              Sign out the others
            </Button>
          )}
        </>
      )}
    </QueryState>
  );
}
