import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import {
  BookOpen,
  BrainCircuit,
  Check,
  CirclePlus,
  Home,
  KeyRound,
  LibraryBig,
  LogOut,
  MoonStar,
  PencilLine,
  Search,
  Send,
  Sparkles,
  Tags,
  Trash2,
  User as UserIcon,
  WandSparkles,
  X,
  Loader2,
  RefreshCw,
} from "lucide-react"
import { toast } from "sonner"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { Toaster } from "@/components/ui/sonner"
import { apiUrl, authHeaders } from "@/lib/apiConfig"
import { supabase, type User } from "@/lib/supabase"

type Memory = {
  id: string
  title: string
  content: string
  category: string
  tags: string[]
  created_at: string
  keywords: string[]
}

type MemoriesResponse = {
  memories: Memory[]
  categories: string[]
  tags: string[]
  count: number
}

type Source = { id?: string; title: string; category?: string }

type ChatMessage = {
  id: string
  role: "assistant" | "user" | "error"
  content: string
  sources?: Source[]
  label?: string
}

type Status = { kind: "success" | "error" | "info"; message: string }

type AuthState = {
  user: User | null
  accessToken: string | null
  loading: boolean
  authenticated: boolean
}

/**
 * Maximum number of retries after a 401 Unauthorized response.
 * Prevents infinite retry loops when a session is genuinely invalid.
 */
const MAX_AUTH_RETRIES = 1

async function api<T>(
  path: string,
  options: RequestInit = {},
  token: string | null = null,
  retryCount: number = 0
): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(token),
      ...(options.headers || {}),
    },
  })

  // If unauthorized and we haven't exhausted retries, attempt token refresh.
  // Supabase's JS client handles token rotation internally; getSession()
  // returns the refreshed access token when available.
  if (response.status === 401 && retryCount < MAX_AUTH_RETRIES) {
    try {
      const { data: { session }, error } = await supabase.auth.getSession()
      if (!error && session?.access_token && session.access_token !== token) {
        // Retry once with the refreshed token
        return api(path, options, session.access_token, retryCount + 1)
      }
    } catch {
      // Refresh failed: invalidate React auth state to stay synchronized
      // with Supabase.  The original 401 error propagates to the caller.
      setAuthStateFn((prev: AuthState) => ({
        ...prev,
        user: null,
        accessToken: null,
        authenticated: false,
        loading: false,
      }))
      // Fall through: propagate the original 401 error
    }
  }

  let data: unknown
  try {
    data = await response.json()
  } catch {
    data = null
  }
  if (!response.ok) {
    const message =
      typeof data === "object" && data && "error" in data
        ? String((data as { error: unknown }).error)
        : `Request failed (${response.status}).`
    throw new Error(message)
  }
  return data as T
}

function splitTags(value: string): string[] {
  const seen = new Set<string>()
  return value
    .split(",")
    .map((tag) => tag.trim())
    .filter((tag) => {
      if (!tag) return false
      const key = tag.toLowerCase()
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
}

function mergeTags(current: string, added: string[]): string {
  const existing = splitTags(current)
  const existingKeys = new Set(existing.map((tag) => tag.toLowerCase()))
  const newTags = added.filter((tag) => {
    const key = tag.trim().toLowerCase()
    if (!key || existingKeys.has(key)) return false
    existingKeys.add(key)
    return true
  })
  return [...existing, ...newTags].join(", ")
}

function formatDate(value: string): string {
  if (!value) return ""
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.replace("T", " ")
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
}

function snippet(value: string, length = 180): string {
  const clean = value.replace(/\s+/g, " ").trim()
  return clean.length > length ? `${clean.slice(0, length).trim()}…` : clean
}

function MemoryPulse() {
  return (
    <div className="memory-pulse" aria-hidden="true">
      <div className="memory-pulse-ring ring-outer" />
      <div className="memory-pulse-ring ring-middle" />
      <div className="memory-pulse-ring ring-inner" />
      <div className="memory-pulse-core">
        <Sparkles className="size-7" />
      </div>
      <div className="memory-pulse-scan" />
      <div className="memory-pulse-particle particle-a" />
      <div className="memory-pulse-particle particle-b" />
      <div className="memory-pulse-particle particle-c" />
    </div>
  )
}

function MemoryItem({ memory, selected, onSelect }: { memory: Memory; selected: boolean; onSelect: () => void }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`memory-item group w-full rounded-xl border p-3.5 text-left transition-all duration-300 ${selected ? "border-emerald-500/50 bg-emerald-500/10 shadow-[0_0_28px_rgba(16,185,129,.08)]" : "border-white/8 bg-white/[.025] hover:-translate-y-0.5 hover:border-emerald-500/30 hover:bg-emerald-500/[.055]"}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-foreground">{memory.title}</p>
          <p className="mt-1 line-clamp-2 text-xs leading-5 text-muted-foreground">{snippet(memory.content, 120)}</p>
        </div>
        <span className="mt-1 size-2 shrink-0 rounded-full bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,.8)]" />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <Badge variant="secondary" className="rounded-full border-emerald-500/15 bg-emerald-500/10 text-emerald-300">
          {memory.category || "General"}
        </Badge>
        {memory.tags.slice(0, 3).map((tag) => (
          <Badge key={tag} variant="outline" className="rounded-full border-white/10 text-[10px] text-muted-foreground">
            {tag}
          </Badge>
        ))}
      </div>
      <p className="mt-3 text-[10px] text-muted-foreground">{formatDate(memory.created_at)}</p>
    </button>
  )
}

function EmptyState({ title, body }: { title: string; body: string }) {
  return (
    <div className="empty-state flex min-h-44 flex-col items-center justify-center rounded-xl border border-dashed border-emerald-500/20 bg-emerald-500/[.025] p-6 text-center">
      <div className="mb-3 flex size-11 items-center justify-center rounded-full border border-emerald-500/20 bg-emerald-500/10 text-emerald-400">
        <Sparkles className="size-5" />
      </div>
      <p className="text-sm font-medium text-foreground">{title}</p>
      <p className="mt-1 max-w-xs text-xs leading-5 text-muted-foreground">{body}</p>
    </div>
  )
}

let setAuthStateFn: React.Dispatch<React.SetStateAction<AuthState>>

export default function App() {
  const [memories, setMemories] = useState<Memory[]>([])
  const [categories, setCategories] = useState<string[]>(["General"])
  const [tags, setTags] = useState<string[]>([])
  const [query, setQuery] = useState("")
  const [results, setResults] = useState<Memory[]>([])
  const [resultsQuery, setResultsQuery] = useState("")
  const [activeList, setActiveList] = useState<"memories" | "results">("memories")
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [title, setTitle] = useState("")
  const [content, setContent] = useState("")
  const [category, setCategory] = useState("General")
  const [memoryTags, setMemoryTags] = useState("")
  const [formError, setFormError] = useState("")
  const [saving, setSaving] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const [deleteId, setDeleteId] = useState<string | null>(null)
  const [status, setStatus] = useState<Status>({ kind: "info", message: "Ready. Loading your memories…" })
  const [aiInput, setAiInput] = useState("")
  const [aiBusy, setAiBusy] = useState(false)
  const [aiStatus] = useState("Checking Gemini…")
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content: "Ask anything about your saved memories. I retrieve relevant notes and answer only from what you have saved.",
    },
  ])
  const messagesEndRef = useRef<HTMLDivElement | null>(null)
  const searchInputRef = useRef<HTMLInputElement | null>(null)
  const titleInputRef = useRef<HTMLInputElement | null>(null)

  // Auth state
  const [authState, setAuthStateInner] = useState<AuthState>({
    user: null,
    accessToken: null,
    loading: true,
    authenticated: false,
  })
  setAuthStateFn = setAuthStateInner

  // Memory loading state
  const [isMemoriesLoading, setIsMemoriesLoading] = useState(false)
  const [memoriesError, setMemoriesError] = useState<string | null>(null)

  const selectedMemory = memories.find((memory) => memory.id === (editingId || selectedId)) || null
  const recentMemories = memories.slice(0, 4)
  const categoryOptions = useMemo(() => [...new Set(["General", ...categories, ...memories.map((m) => m.category)])].sort(), [categories, memories])
  const resultCount = results.length

  const report = useCallback((kind: Status["kind"], message: string, toastToo = true) => {
    setStatus({ kind, message })
    if (!toastToo) return
    if (kind === "success") toast.success(message)
    else if (kind === "error") toast.error(message)
    else toast.info(message)
  }, [])

  const refreshMemories = useCallback(async () => {
    const { user } = authState
    if (!user) return
    setIsMemoriesLoading(true)
    setMemoriesError(null)
    try {
      const data = await api<MemoriesResponse>("/api/memories", {}, authState.accessToken)
      setMemories(data.memories)
      setCategories(data.categories)
      setTags(data.tags)
      return data
    } catch (error) {
      const message = error instanceof Error ? error.message : "Failed to load memories."
      setMemoriesError(message)
      throw error
    } finally {
      setIsMemoriesLoading(false)
    }
  }, [authState.user, authState.accessToken])

  // Initialize auth and load memories
  useEffect(() => {
    let cancelled = false
    async function initialize() {
      try {
        const { data: { session }, error: _error } = await supabase.auth.getSession()
        if (!cancelled) {
          if (session?.user) {
            setAuthStateFn({
              user: { id: session.user.id, email: session.user.email ?? null },
              accessToken: session.access_token,
              loading: false,
              authenticated: true,
            })
          } else {
            setAuthStateFn({ user: null, accessToken: null, loading: false, authenticated: false })
          }
        }
      } catch {
        if (!cancelled) setAuthStateFn({ user: null, accessToken: null, loading: false, authenticated: false })
      }
    }
    initialize()
    return () => { cancelled = true }
  }, [])

  // Listen to auth state changes
  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "SIGNED_IN" && session?.user) {
        const newUserId = session.user.id
        if (authState.user?.id !== newUserId) {
          resetEditor()
        }
        setAuthStateFn({ user: { id: session.user.id, email: session.user.email ?? null }, accessToken: session.access_token, loading: false, authenticated: true })
        setIsMemoriesLoading(false)
        setMemoriesError(null)
        void refreshMemories()
      } else if (event === "SIGNED_OUT") {
        setAuthStateFn({ user: null, accessToken: null, loading: false, authenticated: false })
        setMemories([])
        setResults([])
        setCategories(["General"])
        setTags([])
        setIsMemoriesLoading(false)
        setMemoriesError(null)
        resetEditor()
      }
    })
    return () => subscription?.unsubscribe()
  }, [])

  const loadMemoriesIfAuthenticated = useCallback(async () => {
    if (authState.user) {
      await refreshMemories()
    }
  }, [authState.user, refreshMemories])

  useEffect(() => {
    loadMemoriesIfAuthenticated()
  }, [loadMemoriesIfAuthenticated])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [messages, aiBusy])

  function resetEditor() {
    setEditingId(null)
    setSelectedId(null)
    setTitle("")
    setContent("")
    setCategory("General")
    setMemoryTags("")
    setFormError("")
    requestAnimationFrame(() => titleInputRef.current?.focus())
  }

  function loadMemory(memory: Memory) {
    setSelectedId(memory.id)
    setEditingId(memory.id)
    setTitle(memory.title)
    setContent(memory.content)
    setCategory(memory.category || "General")
    setMemoryTags(memory.tags.join(", "))
    setFormError("")
    report("info", `Viewing “${memory.title}”. Edit and save changes, or delete it.`, false)
    document.getElementById("editor")?.scrollIntoView({ behavior: "smooth", block: "start" })
  }

  async function saveMemory(event?: React.FormEvent) {
    event?.preventDefault()
    const wasEditing = Boolean(editingId)
    const trimmedTitle = title.trim()
    const trimmedContent = content.trim()
    if (!trimmedTitle) {
      setFormError("Title is required.")
      report("error", "Title is required.")
      return
    }
    if (!trimmedContent) {
      setFormError("Content is required.")
      report("error", "Content is required.")
      return
    }

    setSaving(true)
    setFormError("")
    try {
      const payload = {
        title: trimmedTitle,
        content: trimmedContent,
        category: category.trim() || "General",
        tags: splitTags(memoryTags),
      }
      let saved: Memory
      if (editingId) {
        const response = await api<{ memory: Memory }>(`/api/memories/${editingId}`, { method: "PUT", body: JSON.stringify(payload) }, authState.accessToken)
        saved = response.memory
        report("success", `Memory “${saved.title}” updated.`)
      } else {
        const response = await api<{ memory: Memory }>("/api/memories", { method: "POST", body: JSON.stringify(payload) }, authState.accessToken)
        saved = response.memory
        report("success", `Memory “${saved.title}” saved.`)
      }
      await refreshMemories()
      if (query.trim()) await searchMemories(query, false)
      loadMemory(saved)
      setStatus({ kind: "success", message: `Memory “${saved.title}” ${wasEditing ? "updated" : "saved"}.` })
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not save memory."
      setFormError(message)
      report("error", message)
    } finally {
      setSaving(false)
    }
  }

  async function deleteMemory() {
    if (!deleteId) return
    try {
      await api(`/api/memories/${deleteId}`, { method: "DELETE" }, authState.accessToken)
      const removed = memories.find((memory) => memory.id === deleteId)
      setDeleteId(null)
      if (editingId === deleteId || selectedId === deleteId) resetEditor()
      await refreshMemories()
      setResults((current) => current.filter((memory) => memory.id !== deleteId))
      report("success", `Memory “${removed?.title || "selected"}” deleted.`)
    } catch (error) {
      report("error", error instanceof Error ? error.message : "Could not delete memory.")
    }
  }

  async function extractKeywords() {
    const source = [title, content, memoryTags].filter(Boolean).join("\n").trim()
    if (!source) {
      report("error", "Add a title or content first.")
      return
    }
    setExtracting(true)
    try {
      const response = await api<{ keywords: string[] }>("/api/ai/extract-keywords", {
        method: "POST",
        body: JSON.stringify({ text: source, max_keywords: 8 }),
      }, authState.accessToken)
      const existing = splitTags(memoryTags)
      setMemoryTags(mergeTags(memoryTags, response.keywords))
      report(
        "success",
        response.keywords.length
          ? `Keywords added${response.keywords.length > existing.length ? "" : ""}: ${response.keywords.join(", ")}`
          : "No new keywords found.",
      )
    } catch (error) {
      report("error", error instanceof Error ? error.message : "Keyword extraction failed.")
    } finally {
      setExtracting(false)
    }
  }

  async function searchMemories(searchQuery = query, announce = true) {
    const q = searchQuery.trim()
    try {
      if (!q) {
        const data = await refreshMemories()
        if (!data) return
        setResults(data.memories)
        setResultsQuery("")
        setActiveList("memories")
        if (announce) report("info", "Showing all saved memories.")
        return
      }
      const response = await api<{ results: Memory[]; count: number }>(`/api/search?q=${encodeURIComponent(q)}`, {}, authState.accessToken)
      setResults(response.results)
      setResultsQuery(q)
      setActiveList("results")
      if (announce) report(response.count ? "success" : "info", `Found ${response.count} memor${response.count === 1 ? "y" : "ies"} for “${q}”.`)
    } catch (error) {
      report("error", error instanceof Error ? error.message : "Search failed.")
    }
  }

  function appendMessage(message: Omit<ChatMessage, "id">) {
    setMessages((current) => [...current, { ...message, id: crypto.randomUUID() }])
  }

  async function askAi(question?: string) {
    const queryText = (question ?? aiInput).trim()
    if (!queryText) {
      report("error", "Type a question for the AI assistant.")
      return
    }
    setAiBusy(true)
    appendMessage({ role: "user", content: queryText, label: "You" })
    setAiInput("")
    try {
      const response = await api<{ answer: string; sources: Source[]; retrieved?: Memory[] }>("/api/ai/ask", {
        method: "POST",
        body: JSON.stringify({ query: queryText, limit: 5 }),
      }, authState.accessToken)
      appendMessage({ role: "assistant", content: response.answer, sources: response.sources, label: "Assistant" })
      if (response.retrieved?.length) {
        setResults(response.retrieved)
        setResultsQuery(queryText)
      }
      report("success", response.sources?.length ? "Answer generated from your saved memories." : "No relevant saved memories found.")
    } catch (error) {
      const message = error instanceof Error ? error.message : "AI request failed."
      appendMessage({ role: "error", content: message, label: "Assistant" })
      report("error", message)
    } finally {
      setAiBusy(false)
    }
  }

  async function runMemoryAi(kind: "summarize" | "related" | "key-points") {
    const memoryId = editingId || selectedId
    const queryText = aiInput.trim() || query.trim()
    const topic = memoryId ? selectedMemory?.title || "" : queryText
    if (!memoryId && !queryText && kind !== "key-points") {
      report("error", "Select a memory or type a topic first.")
      return
    }
    const userLabels = { summarize: "Summarize selected memory", related: `Summarize related notes${topic ? `: ${topic}` : ""}`, "key-points": `Extract key points${topic ? `: ${topic}` : ""}` }
    appendMessage({ role: "user", content: userLabels[kind], label: "You" })
    setAiBusy(true)
    try {
      const endpoint = kind === "summarize" ? "/api/ai/summarize" : kind === "related" ? "/api/ai/summarize-related" : "/api/ai/key-points"
      const response = await api<{ answer: string; sources: Source[]; query?: string }>(endpoint, {
        method: "POST",
        body: JSON.stringify({ memory_id: memoryId, query: queryText, id: memoryId }),
      }, authState.accessToken)
      appendMessage({ role: "assistant", content: response.answer, sources: response.sources, label: "Assistant" })
      report("success", kind === "summarize" ? "Memory summarized." : kind === "related" ? "Related memories summarized." : "Key points extracted.")
    } catch (error) {
      const message = error instanceof Error ? error.message : "AI request failed."
      appendMessage({ role: "error", content: message, label: "Assistant" })
      report("error", message)
    } finally {
      setAiBusy(false)
    }
  }

  // Auth handlers
  async function signUp(email: string, password: string) {
    try {
      const { error } = await supabase.auth.signUp({ email, password })
      if (error) throw error
      // After signup, check if a session was created (email confirmation
      // may be required, in which case no session exists yet).
      const { data } = await supabase.auth.getSession()
      if (data?.session?.user) {
        setAuthStateFn({
          user: { id: data.session.user.id, email: data.session.user.email ?? null },
          accessToken: data.session?.access_token ?? null,
          loading: false,
          authenticated: true,
        })
        await refreshMemories()
        resetEditor()
        report("success", "Account created and signed in.")
      } else {
        report("info", "Account created. Please check your email to confirm.")
      }
    } catch (err) {
      report("error", err instanceof Error ? err.message : "Signup failed.")
    }
  }

  async function signIn(email: string, password: string) {
    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({ email, password })
      if (signInError) throw signInError
      const { data } = await supabase.auth.getSession()
      if (data?.session?.user) {
        setAuthStateFn({ user: { id: data.session.user.id, email: data.session.user.email ?? null }, accessToken: data.session?.access_token ?? null, loading: false, authenticated: true })
        await refreshMemories()
        resetEditor()
        report("success", "Signed in successfully.")
      }
    } catch (err) {
      report("error", err instanceof Error ? err.message : "Login failed.")
    }
  }

  async function signOut() {
    try {
      await supabase.auth.signOut()
    } catch {
      // Ignore errors on sign out
    }
    setAuthStateFn({ user: null, accessToken: null, loading: false, authenticated: false })
    setMemories([])
    setResults([])
    setCategories(["General"])
    setTags([])
    resetEditor()
    report("info", "Signed out.")
  }

  return (
    <div className="app-shell min-h-screen bg-background text-foreground">
      <Toaster theme="dark" position="bottom-right" richColors closeButton />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-emerald-500 focus:p-3">
        Skip to content
      </a>

      {/* Authentication wrapper - if not authenticated, show login/signup */}
      {!authState.authenticated && !authState.loading ? (
        <div className="min-h-screen bg-background flex items-center justify-center">
          <div className="max-w-md w-full p-4">
            <Card className="rounded-2xl shadow-2xl">
              <CardHeader>
                <div className="flex items-center gap-2">
                  <BrainCircuit className="size-6 text-emerald-400" />
                  <CardTitle>Welcome to Memory Vault</CardTitle>
                </div>
                <CardDescription>Sign in to access your personal memories</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Tabs defaultValue="login" className="w-full">
                  <TabsList>
                    <TabsTrigger value="login">Sign In</TabsTrigger>
                    <TabsTrigger value="signup">Create Account</TabsTrigger>
                  </TabsList>
                  <TabsContent value="login">
                    <form onSubmit={(e) => {
                      e.preventDefault()
                      const form = e.target as HTMLFormElement
                      const email = (form.elements.namedItem("email") as HTMLInputElement).value
                      const password = (form.elements.namedItem("password") as HTMLInputElement).value
                      void signIn(email, password)
                    }} className="space-y-3">
                      <div className="space-y-2">
                        <label htmlFor="login-email" className="text-xs font-medium text-foreground">Email</label>
                        <Input id="login-email" name="email" type="email" placeholder="you@example.com" className="w-full" required />
                      </div>
                      <div className="space-y-2">
                        <label htmlFor="login-password" className="text-xs font-medium text-foreground">Password</label>
                        <Input id="login-password" name="password" type="password" placeholder="••••••••" className="w-full" required />
                      </div>
                      <Button type="submit" className="w-full bg-emerald-500 text-black hover:bg-emerald-400">Sign In</Button>
                    </form>
                  </TabsContent>
                  <TabsContent value="signup">
                    <form onSubmit={(e) => {
                      e.preventDefault()
                      const form = e.target as HTMLFormElement
                      const email = (form.elements.namedItem("email") as HTMLInputElement).value
                      const password = (form.elements.namedItem("password") as HTMLInputElement).value
                      void signUp(email, password)
                    }} className="space-y-3">
                      <div className="space-y-2">
                        <label htmlFor="signup-email" className="text-xs font-medium text-foreground">Email</label>
                        <Input id="signup-email" name="email" type="email" placeholder="you@example.com" className="w-full" required />
                      </div>
                      <div className="space-y-2">
                        <label htmlFor="signup-password" className="text-xs font-medium text-foreground">Password</label>
                        <Input id="signup-password" name="password" type="password" placeholder="••••••••" className="w-full" required />
                      </div>
                      <Button type="submit" className="w-full bg-emerald-500 text-black hover:bg-emerald-400">Create Account</Button>
                    </form>
                  </TabsContent>
                </Tabs>
              </CardContent>
            </Card>
          </div>
        </div>
      ) : (
        <>
          <aside className="app-sidebar fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-emerald-500/10 bg-black/65 p-4 backdrop-blur-xl lg:flex">
            <div className="flex items-center gap-3 rounded-xl border border-emerald-500/15 bg-emerald-500/[.06] p-3">
              <div className="flex size-10 items-center justify-center rounded-xl bg-emerald-500 text-black shadow-[0_0_28px_rgba(16,185,129,.25)]">
                <BrainCircuit className="size-5" />
              </div>
              <div>
                <p className="text-sm font-semibold tracking-tight">Memory Vault</p>
                <p className="text-[10px] text-emerald-300/70">AI Personal Memory</p>
              </div>
            </div>

            <nav className="mt-7 space-y-1" aria-label="Main navigation">
              {[
                { href: "#top", label: "Dashboard", icon: Home },
                { href: "#memories", label: "Memories", icon: LibraryBig },
                { href: "#editor", label: "New Memory", icon: PencilLine, onClick: resetEditor },
                { href: "#ai", label: "AI Assistant", icon: Sparkles },
                { href: "#memories", label: "Categories & Tags", icon: Tags },
              ].map((item) => {
                const Icon = item.icon
                return (
                  <a key={item.label} href={item.href} onClick={item.onClick} className="nav-link flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm text-muted-foreground transition hover:bg-emerald-500/10 hover:text-emerald-300">
                    <Icon className="size-4" /> {item.label}
                  </a>
                )
              })}
            </nav>

            <Separator className="my-5 bg-emerald-500/10" />

            <div className="space-y-3 rounded-xl border border-white/8 bg-white/[.025] p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">Secure vault</span>
                <span className="flex items-center gap-1.5 text-emerald-400"><Check className="size-3" /> Private</span>
              </div>
              <p className="text-[10px] leading-4 text-muted-foreground">Memories are stored in Supabase PostgreSQL with row-level security. Only you can access your data.</p>
            </div>

            <div className="mt-auto rounded-xl border border-emerald-500/15 bg-emerald-500/[.045] p-3">
              <div className="flex items-center gap-2 text-xs text-emerald-300 mb-2">
                <UserIcon className="size-3.5" />
                <span className="text-sm font-medium">{authState.user?.email || "Guest"}</span>
              </div>
              <Button variant="destructive" className="w-full" onClick={signOut}>
                <LogOut className="size-4" /> Sign Out
              </Button>
            </div>
          </aside>

          <div className="lg:pl-64">
            <header className="app-header sticky top-0 z-20 border-b border-emerald-500/10 bg-background/85 px-4 py-3 backdrop-blur-xl sm:px-6 lg:px-8">
              <div className="mx-auto flex max-w-[1540px] flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
                <div className="flex items-center gap-3 lg:hidden">
                  <div className="flex size-9 items-center justify-center rounded-xl bg-emerald-500 text-black"><BrainCircuit className="size-4" /></div>
                  <p className="font-semibold">AI Personal Memory Assistant</p>
                </div>
                <form onSubmit={(event) => { event.preventDefault(); void searchMemories() }} className="flex min-w-0 flex-1 items-center gap-2 xl:max-w-3xl">
                  <div className="relative min-w-0 flex-1">
                    <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-emerald-500/70" />
                    <Input ref={searchInputRef} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search memories or ask anything in natural language…" className="h-11 rounded-xl border-emerald-500/15 bg-white/[.035] pl-10 pr-4 shadow-inner shadow-black/30 placeholder:text-muted-foreground/70 focus-visible:border-emerald-500/50" aria-label="Search memories" />
                  </div>
                  <Button type="submit" variant="secondary" className="h-11 rounded-xl border border-emerald-500/15 bg-white/[.045] hover:bg-emerald-500/10 hover:text-emerald-300">Search</Button>
                  <Button type="button" className="h-11 rounded-xl bg-emerald-500 text-black hover:bg-emerald-400 shadow-[0_0_24px_rgba(16,185,129,.18)]" onClick={() => void askAi(query || undefined)} disabled={aiBusy}><Sparkles className="size-4" /> <span className="hidden sm:inline">Ask AI</span></Button>
                </form>
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2 rounded-full border border-emerald-500/15 bg-emerald-500/[.055] px-3 py-2 text-xs text-emerald-300"><span className="size-1.5 animate-pulse rounded-full bg-emerald-400" /> {memories.length} memories</div>
                  <Button type="button" variant="outline" className="h-10 rounded-xl border-emerald-500/20 hover:bg-emerald-500/10 hover:text-emerald-300" onClick={() => { resetEditor(); document.getElementById("editor")?.scrollIntoView({ behavior: "smooth" }) }}><CirclePlus className="size-4" /> <span className="hidden sm:inline">New</span></Button>
                </div>
              </div>
            </header>

            <main id="main" className="mx-auto max-w-[1540px] space-y-6 px-4 py-6 sm:px-6 lg:px-8">
              <section id="top" className="memory-hero relative overflow-hidden rounded-3xl border border-emerald-500/15 bg-[radial-gradient(circle_at_85%_20%,rgba(16,185,129,.14),transparent_34%),linear-gradient(135deg,rgba(255,255,255,.045),rgba(255,255,255,.012))] p-6 sm:p-8 lg:p-10">
                <div className="pointer-events-none absolute inset-0 opacity-30 [background-image:linear-gradient(rgba(16,185,129,.06)_1px,transparent_1px),linear-gradient(90deg,rgba(16,185,129,.06)_1px,transparent_1px)] [background-size:32px_32px]" />
                <div className="relative grid items-center gap-8 lg:grid-cols-[1.2fr_.8fr]">
                  <div className="max-w-2xl">
                    <Badge className="mb-4 rounded-full border-emerald-500/25 bg-emerald-500/10 px-3 py-1 text-emerald-300" variant="outline"><Sparkles className="mr-1 size-3" /> PRIVATE SECOND BRAIN</Badge>
                    <h1 className="text-balance text-4xl font-semibold tracking-[-.04em] text-foreground sm:text-5xl lg:text-6xl">Remember everything.<span className="block text-emerald-400">Ask anything.</span></h1>
                    <p className="mt-4 max-w-xl text-sm leading-6 text-muted-foreground sm:text-base">Save notes, reminders, ideas and important information. Trie search + dictionary retrieval + Gemini turn your memories into answers, summaries and key points—without inventing anything.</p>
                    <div className="mt-6 flex flex-wrap gap-2">{["What did I save about my Python project?", "Summarize my recent ideas", "Find notes about my exam"].map((prompt) => (<button key={prompt} type="button" onClick={() => { setAiInput(prompt); void askAi(prompt); document.getElementById("ai")?.scrollIntoView({ behavior: "smooth" }) }} className="rounded-full border border-emerald-500/15 bg-emerald-500/[.055] px-3 py-1.5 text-xs text-emerald-200/90 transition hover:-translate-y-0.5 hover:bg-emerald-500/10 hover:text-emerald-300">{prompt}</button>))}</div>
                  </div>
                  <MemoryPulse />
                </div>
              </section>

              <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Memory statistics">
                {[{ label: "Saved memories", value: memories.length, icon: BookOpen }, { label: "Categories", value: categoryOptions.length, icon: LibraryBig }, { label: "Tags", value: tags.length, icon: Tags }, { label: "Searchable keywords", value: memories.reduce((sum, memory) => sum + memory.keywords.length, 0), icon: KeyRound }].map((stat, index) => {
                  const Icon = stat.icon
                  return (
                    <Card key={stat.label} className={`memory-card rounded-2xl border-emerald-500/10 bg-card/80 shadow-none stagger-${index + 1}`}>
                      <CardContent className="flex items-center justify-between p-5">
                        <div><p className="text-xs text-muted-foreground">{stat.label}</p><p className="mt-2 text-3xl font-semibold tracking-tight text-foreground">{stat.value}</p></div>
                        <div className="rounded-xl border border-emerald-500/15 bg-emerald-500/10 p-2.5 text-emerald-400"><Icon className="size-4" /></div>
                      </CardContent>
                    </Card>
                  )
                })}
              </section>

              <section className="grid items-start gap-5 xl:grid-cols-[.95fr_1.15fr_1.1fr]">
                {/* Memory dashboard + results */}
                <Card id="memories" className="memory-card flex min-h-[650px] flex-col rounded-2xl border-emerald-500/10 bg-card/90 shadow-[0_24px_80px_rgba(0,0,0,.22)]">
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between gap-3"><div><CardTitle className="text-sm">Saved Memories</CardTitle><CardDescription className="mt-1">Browse, search, recall</CardDescription></div><Button size="sm" variant="ghost" className="h-8 rounded-lg text-emerald-300 hover:bg-emerald-500/10" onClick={() => { resetEditor(); }}><CirclePlus className="size-3.5" /> New</Button></div>
                  </CardHeader>
                  <CardContent className="flex min-h-0 flex-1 flex-col px-3 pb-3">
                    <Tabs value={activeList} onValueChange={(value) => setActiveList(value as "memories" | "results")} className="flex min-h-0 flex-1 flex-col">
                      <TabsList className="mx-1 mb-3 grid w-[calc(100%-.5rem)] grid-cols-2 rounded-xl bg-black/35">
                        <TabsTrigger value="memories" className="rounded-lg data-[state=active]:bg-emerald-500 data-[state=active]:text-black">All ({memories.length})</TabsTrigger>
                        <TabsTrigger value="results" className="rounded-lg data-[state=active]:bg-emerald-500 data-[state=active]:text-black">Results ({resultCount})</TabsTrigger>
                      </TabsList>
                      <TabsContent value="memories" className="min-h-0 flex-1 data-[state=inactive]:hidden">
                        {isMemoriesLoading ? (
                          <div className="flex flex-col items-center justify-center h-full py-10">
                            <Loader2 className="w-8 h-8 animate-spin text-emerald-500" />
                            <p className="mt-3 text-xs text-muted-foreground">Loading your memories…</p>
                          </div>
                        ) : memoriesError ? (
                          <div className="flex flex-col items-center justify-center h-full py-10 text-center">
                            <p className="text-sm text-destructive mb-3">{memoriesError}</p>
                            <Button variant="outline" onClick={() => void refreshMemories()} className="flex items-center gap-1">
                              <RefreshCw className="w-4 h-4" /> Retry
                            </Button>
                          </div>
                        ) : memories.length ? (
                          <ScrollArea className="h-[475px] pr-2">
                            <div className="space-y-2">{memories.map((memory) => <MemoryItem key={memory.id} memory={memory} selected={memory.id === selectedId} onSelect={() => loadMemory(memory)} />)}</div>
                          </ScrollArea>
                        ) : (
                          <EmptyState title="No memories yet" body="Create your first note, reminder, idea, or piece of important information." />
                        )}
                      </TabsContent>
                      <TabsContent value="results" className="min-h-0 flex-1 data-[state=inactive]:hidden">{results.length ? (<ScrollArea className="h-[475px] pr-2"><div className="space-y-2"><p className="px-1 pb-1 text-[10px] text-muted-foreground">{resultCount} result{resultCount === 1 ? "" : "s"}{resultsQuery ? ` for “${resultsQuery}”` : ""}</p>{results.map((memory) => <MemoryItem key={memory.id} memory={memory} selected={memory.id === selectedId} onSelect={() => loadMemory(memory)} />)}</div></ScrollArea>) : <EmptyState title="No results found" body="Try different keywords, a tag, a category, or a simpler phrase." />}</TabsContent>
                    </Tabs>
                    <div className="mt-3 border-t border-white/8 pt-3">
                      <p className="text-[10px] uppercase tracking-[.14em] text-muted-foreground">Recent</p>
                      <div className="mt-2 flex flex-wrap gap-1.5">{recentMemories.map((memory) => <span key={memory.id} className="max-w-32 truncate rounded-full border border-white/8 px-2 py-1 text-[10px] text-muted-foreground">{memory.title}</span>)}</div>
                    </div>
                  </CardContent>
                </Card>

                {/* Create / edit */}
                <Card id="editor" className="memory-card rounded-2xl border-emerald-500/10 bg-card/90 shadow-[0_24px_80px_rgba(0,0,0,.22)]">
                  <CardHeader className="pb-4">
                    <div className="flex items-start justify-between gap-3"><div><CardTitle className="flex items-center gap-2 text-sm">{editingId ? <PencilLine className="size-4 text-emerald-400" /> : <CirclePlus className="size-4 text-emerald-400" />}{editingId ? "Edit Memory" : "Create Memory"}</CardTitle><CardDescription className="mt-1">{editingId ? "Update anything. Changes autosave when you save." : "Capture a note, idea, reminder, or fact."}</CardDescription></div>{editingId && <Badge variant="outline" className="rounded-full border-emerald-500/20 text-emerald-300">Saved</Badge>}</div>
                  </CardHeader>
                  <CardContent>
                    <form onSubmit={saveMemory} className="space-y-4">
                      <div className="space-y-1.5"><label htmlFor="memory-title" className="text-xs font-medium text-foreground">Title <span className="text-emerald-400">*</span></label><Input id="memory-title" ref={titleInputRef} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="e.g. Python Project, Weekend Plan, Product Idea" className="rounded-xl border-emerald-500/12 bg-black/30" maxLength={160} /></div>
                      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
                        <div className="space-y-1.5"><label htmlFor="memory-category" className="text-xs font-medium">Category</label><Input id="memory-category" list="memory-categories" value={category} onChange={(event) => setCategory(event.target.value)} placeholder="General" className="rounded-xl border-emerald-500/12 bg-black/30" maxLength={80} /><datalist id="memory-categories">{categoryOptions.map((item) => <option key={item} value={item} />)}</datalist></div>
                        <div className="space-y-1.5"><label htmlFor="memory-tags" className="text-xs font-medium">Tags</label><Input id="memory-tags" value={memoryTags} onChange={(event) => setMemoryTags(event.target.value)} placeholder="python, project, reminder" className="rounded-xl border-emerald-500/12 bg-black/30" /></div>
                      </div>
                      <div className="space-y-1.5"><div className="flex items-center justify-between"><label htmlFor="memory-content" className="text-xs font-medium text-foreground">Content <span className="text-emerald-400">*</span></label><span className="text-[10px] text-muted-foreground">{content.length} chars</span></div><Textarea id="memory-content" value={content} onChange={(event) => setContent(event.target.value)} placeholder="Write what you want to remember…" className="min-h-36 resize-y rounded-xl border-emerald-500/12 bg-black/30 leading-6" /></div>
                      {selectedMemory && editingId && <p className="flex items-center gap-1.5 text-[10px] text-muted-foreground"><MoonStar className="size-3" /> Created {formatDate(selectedMemory.created_at)}</p>}
                      {formError && <div role="alert" className="rounded-xl border border-red-500/25 bg-red-500/10 px-3 py-2 text-xs text-red-300">{formError}</div>}
                      <div className="flex flex-wrap gap-2"><Button type="submit" className="rounded-xl bg-emerald-500 text-black hover:bg-emerald-400" disabled={saving}><Check className="size-4" />{saving ? "Saving…" : editingId ? "Save Changes" : "Add Memory"}</Button><Button type="button" variant="secondary" className="rounded-xl" onClick={extractKeywords} disabled={extracting}><WandSparkles className="size-4" />{extracting ? "Extracting…" : "AI Keywords"}</Button></div><Separator className="bg-white/8" /><div className="flex flex-wrap gap-2"><Button type="button" variant="ghost" className="rounded-xl text-muted-foreground hover:text-foreground" onClick={resetEditor}><X className="size-4" /> Clear</Button>{editingId && <Button type="button" variant="destructive" className="rounded-xl" onClick={() => setDeleteId(editingId)}><Trash2 className="size-4" /> Delete</Button>}</div>
                    </form>
                  </CardContent>
                </Card>

                {/* AI assistant */}
                <Card id="ai" className="memory-card flex min-h-[650px] flex-col rounded-2xl border-emerald-500/15 bg-card/95 shadow-[0_24px_90px_rgba(16,185,129,.08)]">
                  <CardHeader className="pb-3">
                    <div className="flex items-center justify-between"><div><CardTitle className="flex items-center gap-2 text-sm"><span className="flex size-7 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400"><Sparkles className="size-3.5" /></span>AI Assistant</CardTitle><CardDescription className="mt-1">Grounded in your saved memories</CardDescription></div><Badge variant="outline" className="rounded-full border-emerald-500/20 bg-emerald-500/5 text-[9px] text-emerald-300">Gemini</Badge></div>
                    <p className="mt-2 truncate text-[10px] text-muted-foreground" title={aiStatus}>{aiStatus}</p>
                  </CardHeader>
                  <CardContent className="flex min-h-0 flex-1 flex-col p-0">
                    <ScrollArea className="max-h-[390px] min-h-0 flex-1 px-4">
                      <div className="space-y-4 pb-4" aria-live="polite">
                        {messages.map((message) => (
                          <div key={message.id} className={`chat-message flex ${message.role === "user" ? "justify-end" : "justify-start"}`}>
                            <div className={`max-w-[92%] rounded-2xl px-3.5 py-3 text-xs leading-5 ${message.role === "user" ? "rounded-br-md bg-emerald-500 text-black" : message.role === "error" ? "rounded-bl-md border border-red-500/25 bg-red-500/10 text-red-200" : "rounded-bl-md border border-emerald-500/12 bg-black/35 text-foreground"}`}>
                              <p className={`mb-1.5 text-[9px] font-semibold uppercase tracking-[.12em] ${message.role === "user" ? "text-black/60" : message.role === "error" ? "text-red-300/70" : "text-emerald-400/80"}`}>{message.role === "user" ? "You" : message.role === "error" ? "Error" : "Assistant"}</p>
                              <div className="whitespace-pre-wrap">{message.content}</div>
                              {!!message.sources?.length && (<div className="mt-3 border-t border-emerald-500/12 pt-2"><p className="mb-1.5 text-[9px] uppercase tracking-wide text-muted-foreground">Sources</p><div className="flex flex-wrap gap-1">{message.sources.map((source, index) => <Badge key={`${source.id || source.title}-${index}`} variant="outline" className="rounded-full border-emerald-500/15 bg-emerald-500/[.04] text-[9px] text-emerald-300">{source.title}</Badge>)}</div></div>)}
                            </div>
                          </div>
                        ))}
                        {aiBusy && (<div className="flex justify-start"><div className="rounded-2xl rounded-bl-md border border-emerald-500/12 bg-black/35 px-3.5 py-3 text-xs text-muted-foreground"><span className="inline-flex items-center gap-1.5"><span className="typing-dot" /><span className="typing-dot animation-delay-150" /><span className="typing-dot animation-delay-300" /> Searching + thinking</span></div></div>)}
                        <div ref={messagesEndRef} />
                      </div>
                    </ScrollArea>
                    <div className="space-y-2 border-t border-emerald-500/10 p-3">
                      <div className="grid grid-cols-3 gap-1.5"><Button type="button" size="sm" variant="secondary" className="h-8 rounded-lg px-1 text-[10px]" onClick={() => void runMemoryAi("summarize")} disabled={aiBusy || !(editingId || selectedId)}>Summarize</Button><Button type="button" size="sm" variant="secondary" className="h-8 rounded-lg px-1 text-[10px]" onClick={() => void runMemoryAi("related")} disabled={aiBusy}>Related</Button><Button type="button" size="sm" variant="secondary" className="h-8 rounded-lg px-1 text-[10px]" onClick={() => void runMemoryAi("key-points")} disabled={aiBusy}>Key Points</Button></div>
                      <form onSubmit={(event) => { event.preventDefault(); void askAi() }} className="flex items-center gap-2 rounded-xl border border-emerald-500/15 bg-black/35 p-1.5"><Input value={aiInput} onChange={(event) => setAiInput(event.target.value)} placeholder="Ask your memories…" className="h-9 min-w-0 flex-1 border-0 bg-transparent px-2 shadow-none focus-visible:ring-0" aria-label="Ask AI assistant" disabled={aiBusy} /><Button type="submit" size="icon" className="size-9 shrink-0 rounded-lg bg-emerald-500 text-black hover:bg-emerald-400" disabled={aiBusy} aria-label="Send question"><Send className="size-4" /></Button></form>
                    </div>
                  </CardContent>
                </Card>
              </section>

              <section className="rounded-2xl border border-emerald-500/10 bg-emerald-500/[.025] px-5 py-4"><div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center"><p className="text-xs text-muted-foreground">Secure cloud storage + AI; no local database. Gemini answers only from retrieved memories.</p><p className="text-[10px] text-emerald-300/70">Trie · Dictionary · Lists · Supabase · Gemini</p></div></section>
            </main>
          </div>

          <div className={`status-bar fixed bottom-4 left-4 right-4 z-40 mx-auto max-w-3xl rounded-2xl border px-4 py-3 text-xs shadow-2xl backdrop-blur-xl sm:left-1/2 sm:right-auto sm:w-[min(48rem,calc(100vw-2rem))] sm:-translate-x-1/2 ${status.kind === "error" ? "border-red-500/30 bg-red-950/90 text-red-200" : status.kind === "success" ? "border-emerald-500/30 bg-emerald-950/90 text-emerald-200" : "border-emerald-500/15 bg-black/85 text-muted-foreground"}`} role={status.kind === "error" ? "alert" : "status"}><span className={`mr-2 inline-block size-2 rounded-full ${status.kind === "error" ? "bg-red-400" : status.kind === "success" ? "bg-emerald-400" : "bg-emerald-500/60"}`} />{status.message}</div>

          <Dialog open={deleteId !== null} onOpenChange={(open) => !open && setDeleteId(null)}>
            <DialogContent className="rounded-2xl border-emerald-500/15 bg-card sm:max-w-md">
              <DialogHeader><DialogTitle>Delete memory?</DialogTitle><DialogDescription>This permanently removes “{memories.find((memory) => memory.id === deleteId)?.title || "this memory"}”. This cannot be undone.</DialogDescription></DialogHeader>
              <DialogFooter><Button variant="ghost" onClick={() => setDeleteId(null)}>Cancel</Button><Button variant="destructive" onClick={() => void deleteMemory()}><Trash2 className="size-4" /> Delete memory</Button></DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}
    </div>
  )
}