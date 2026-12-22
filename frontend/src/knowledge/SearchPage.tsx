import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button } from "@/ui/Button";
import { inputClass } from "@/ui/Field";
import { Empty, LoadError, Loading } from "@/ui/State";

import { documentLink, placeText, previewText } from "./Place";
import { useLibraries, useSearch } from "./queries";

export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const library = params.get("library") ?? "";
  const [text, setText] = useState(query);
  const libraries = useLibraries();
  const search = useSearch(query, library);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim()) setParams({ q: text.trim(), library });
  };
  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <nav aria-label="Breadcrumb" className="text-muted mb-1 text-[13px]">
        <Link to="/knowledge" className="hover:text-ink">
          Knowledge
        </Link>
      </nav>
      <h1 className="mb-4 text-xl font-semibold">Search in documents</h1>
      <form role="search" onSubmit={submit} className="mb-6 flex gap-2 max-sm:flex-wrap">
        <input
          type="search"
          aria-label="Search text"
          className={inputClass}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <select
          aria-label="Library or notebook"
          className={`${inputClass} sm:max-w-52`}
          value={library}
          onChange={(e) => setParams({ q: query, library: e.target.value })}
        >
          <option value="">Everything</option>
          {libraries.data?.map((l) => (
            <option key={l.id} value={l.id}>
              {l.project_name ? `${l.project_name}: ${l.name}` : l.name}
            </option>
          ))}
        </select>
        <Button type="submit" variant="primary">
          Search
        </Button>
      </form>
      {search.isError ? (
        <LoadError error={search.error} onRetry={() => search.refetch()} />
      ) : search.isLoading ? (
        <Loading label="Searching" />
      ) : search.data?.length === 0 ? (
        <Empty title="Nothing fits this search">Try other words, or another library.</Empty>
      ) : (
        <ol className="space-y-3">
          {search.data?.map(({ chunk }) => (
            <li key={chunk.id}>
              <Link to={documentLink(chunk)} className="bg-raised hover:border-accent block rounded-xl border p-4">
                <span className="font-medium">{chunk.title}</span>
                <span className="text-muted ml-2 text-[13px]">{placeText(chunk)}</span>
                <span className="mt-1 line-clamp-4 whitespace-pre-line">{previewText(chunk.text)}</span>
                <span className="text-muted mt-2 block text-[13px]">{chunk.library_name}</span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
