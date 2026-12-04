declare const args: Record<string, unknown>;

interface WorldRunResult {
  exitCode: number;
  stdout: string;
  stderr: string;
}

declare const files: {
  read(path: string): Promise<string>;
  write(path: string, content: string): Promise<void>;
  exists(path: string): Promise<boolean>;
};

declare const world: {
  run(command: string, argv: string[], options?: Record<string, unknown>): Promise<WorldRunResult>;
};

declare const artifact: {
  file(id: string, path: string, meta?: Record<string, unknown>): Promise<void>;
  markdown(id: string, content: string, meta?: Record<string, unknown>): Promise<void>;
};

declare function phase(name: string): void;
declare function report(event: Record<string, unknown>): void;
declare function agent(
  name: string,
  options: { system: string },
): {
  ask<T = string>(prompt: string): Promise<T>;
};
