import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, errorText, type Schema } from "@/api/client";
import { PasswordForm } from "@/auth/PasswordForm";
import { useCan, useMe } from "@/auth/session";
import { REASONING_CHOICES } from "@/chat/Composer";
import { useAvailableModels } from "@/chat/queries";
import { MemoryList } from "@/memory/MemoryList";
import { useChangeMemory } from "@/memory/queries";
import { Button } from "@/ui/Button";
import { Confirm } from "@/ui/Dialog";
import { Field, inputClass, SelectField } from "@/ui/Field";
import { formatDateTime } from "@/ui/format";
import { Section } from "@/ui/Section";
import { QueryState } from "@/ui/State";
import { useToast } from "@/ui/Toast";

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
      {can("chat.use") && (
        <Section
          title="Memory"
          text="What answers know about you in every chat. Only you can see it, and nothing is added unless you do it."
        >
          <OwnMemory />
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
    mutationFn: () => api<Schema["Preferences"]>("me/preferences", "PUT", { ...form, use_memory: preferences.use_memory }),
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

function OwnMemory() {
  const { preferences } = useMe();
  const client = useQueryClient();
  const toast = useToast();
  const [forgetting, setForgetting] = useState(false);
  const forget = useChangeMemory();
  const turn = useMutation({
    mutationFn: (use_memory: boolean) => api("me/preferences", "PUT", { ...preferences, use_memory }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["session"] }),
    onError: (error) => toast(errorText(error), true),
  });
  return (
    <div className="space-y-4">
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="accent-accent size-4"
          disabled={turn.isPending}
          checked={!!preferences.use_memory}
          onChange={(e) => turn.mutate(e.target.checked)}
        />
        Answers use my memory
      </label>
      <MemoryList place={{ scope: "user" }} canEdit />
      <Button variant="ghost" onClick={() => setForgetting(true)}>
        Forget everything about me
      </Button>
      {forgetting && (
        <Confirm
          title="Forget everything about you?"
          text="All of your own memory is erased at once. The memory of projects stays."
          action="Forget everything"
          busy={forget.isPending}
          onClose={() => setForgetting(false)}
          onConfirm={() =>
            forget.mutate(
              { path: "memories", method: "DELETE" },
              { onError: (error) => toast(errorText(error), true), onSettled: () => setForgetting(false) },
            )
          }
        />
      )}
    </div>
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
