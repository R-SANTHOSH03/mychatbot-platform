import Link from "next/link";

export default function Home() {
  return (
    <main className="landing">
      <div>
        <Link href="/" className="logo">MY<span>CHATBOT</span></Link>
        <h1>Your own AI chatbot, trained on <em>your</em> business knowledge.</h1>
        <p>Create a chatbot, upload your documents and add it to your website with one line of code.</p>
        <div className="actions">
          <Link href="/register" className="btn btn-primary">Register your company</Link>
          <Link href="/login" className="btn btn-outline">Log in</Link>
        </div>
      </div>
    </main>
  );
}
