// The esbuild text loader (`build.mjs`) imports a Markdown file as its contents.
declare module '*.md' {
  const text: string;
  export default text;
}
