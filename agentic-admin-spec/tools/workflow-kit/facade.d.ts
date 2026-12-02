declare interface Node<T> extends PromiseLike<T> {}

declare interface Agent {
  ask<T = string>(instructions: string): Node<T>;
}

declare interface AgentPersona {
  system?: string;
  model?: string | ModelRef;
  budget?: { webSearch?: number };
}

declare function agent(name?: string, persona?: string | AgentPersona): Agent;

declare const args: Readonly<Record<string, unknown>>;
declare const run: { readonly id: string; readonly resumedFrom?: string };

declare function phase(name: string): void;
declare function log(message: string): void;
declare function report(item: unknown, artifactId?: string): void;

declare interface GrepMatch {
  path: string;
  line: number;
  text: string;
}

declare const files: {
  glob(pattern: string): Promise<string[]>;
  read(path: string): Promise<string>;
  grep(pattern: string, glob?: string): Promise<GrepMatch[]>;
};

declare interface GitStatus {
  branch?: string;
  clean: boolean;
  staged: string[];
  unstaged: string[];
  untracked: string[];
}

declare interface GitCommit {
  hash: string;
  subject: string;
  author: string;
  date: string;
}

declare const git: {
  changedFiles(base?: string): Promise<string[]>;
  diff(base?: string, path?: string): Promise<string>;
  status(): Promise<GitStatus>;
  log(count?: number): Promise<GitCommit[]>;
};

declare interface WorldRunResult {
  exitCode: number;
  stdout: string;
  stderr: string;
}

declare const world: {
  run(
    cmd: string,
    args?: string[],
    opts?: { timeoutMs?: number; output?: "full" | "discard" | { tail: number } },
  ): Promise<WorldRunResult>;
};

declare interface ArtifactRef {
  id: string;
  version: number;
}

declare interface ArtifactOptions {
  title?: string;
  description?: string;
  primary?: boolean;
}

declare interface ArtifactFileOptions extends ArtifactOptions {
  contentType?: string;
}

declare interface ArtifactField {
  field: string;
  label?: string;
  unit?: string;
}

declare interface ChartSpec extends ArtifactOptions {
  type?: "line" | "bar" | "scatter";
  x: ArtifactField;
  y: ArtifactField | ArtifactField[];
  scale?: "linear" | "log";
  baseline?: ArtifactField;
}

declare interface TableSpec extends ArtifactOptions {
  columns: ArtifactField[];
  key?: string;
}

declare interface MetricsSpec extends ArtifactOptions {
  metrics: ArtifactField[];
}

declare interface BoardSpec extends ArtifactOptions {
  key: string;
  status: string;
  columns: string[];
  cardTitle?: string;
  detail?: ArtifactField[];
}

declare const artifact: {
  file(id: string, path: string, opts?: ArtifactFileOptions): Promise<ArtifactRef>;
  markdown(id: string, content: string, opts?: ArtifactOptions): Promise<ArtifactRef>;
  chart(id: string, spec: ChartSpec): void;
  table(id: string, spec: TableSpec): void;
  metrics(id: string, spec: MetricsSpec): void;
  board(id: string, spec: BoardSpec): void;
};

declare function hole<T>(name: string, prompt?: string): Promise<T>;
declare function hole<T>(name: string, body: () => Promise<T>): Promise<T>;
declare function hole<T>(name: string, prompt: string, body: () => Promise<T>): Promise<T>;

declare interface Channel<T> extends AsyncIterable<T> {
  send(item: T): void;
  close(): void;
}

declare function channel<T>(name?: string): Channel<T>;
declare function future<T>(body: () => Promise<T>): Promise<T>;

declare class ModelRef {
  private constructor();
  private readonly modelRef: never;
}

declare function model(id: string): ModelRef;
