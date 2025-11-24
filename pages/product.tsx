"use client"

import { useEffect, useState } from 'react';
import { useAuth } from '@clerk/nextjs';
import { useRouter } from 'next/router';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkBreaks from 'remark-breaks';
import { fetchEventSource } from '@microsoft/fetch-event-source';

export default function Home() {
    const { isLoaded, isSignedIn, getToken } = useAuth();
    const router = useRouter();
    const [idea, setIdea] = useState<string>('…loading');

    // Redirect to sign-in if not authenticated
    useEffect(() => {
        if (isLoaded && !isSignedIn) {
            router.push('/sign-in');
        }
    }, [isLoaded, isSignedIn, router]);

    // Only start SSE connection if user is authenticated
    useEffect(() => {
        if (!isLoaded || !isSignedIn) {
            return;
        }

        let buffer = '';
        const controller = new AbortController();

        (async () => {
            try {
                const jwt = await getToken();
                if (!jwt) {
                    setIdea('Authentication required');
                    return;
                }

                await fetchEventSource('/api/idea', {
                    headers: {
                        Authorization: `Bearer ${jwt}`
                    },
                    signal: controller.signal,
                    onmessage(ev) {
                        buffer += ev.data;
                        setIdea(buffer);
                    },
                    onerror(err) {
                        console.error('SSE error:', err);
                        throw err; // Stop retrying
                    }
                });
            } catch (err) {
                if (err instanceof Error && err.name !== 'AbortError') {
                    console.error('Failed to connect to SSE:', err);
                }
            }
        })();

        return () => {
            controller.abort();
        };
    }, [isLoaded, isSignedIn, getToken]);

    // Show loading state while checking authentication
    if (!isLoaded) {
        return (
            <main className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800">
                <div className="container mx-auto px-4 py-12">
                    <div className="flex items-center justify-center min-h-screen">
                        <div className="animate-pulse text-gray-400">
                            Loading...
                        </div>
                    </div>
                </div>
            </main>
        );
    }

    // Don't render content if not signed in (will redirect)
    if (!isSignedIn) {
        return null;
    }

    return (
        <main className="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 dark:from-gray-900 dark:to-gray-800">
            <div className="container mx-auto px-4 py-12">
                {/* Header */}
                <header className="text-center mb-12">
                    <h1 className="text-5xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent mb-4">
                        Business Idea Generator
                    </h1>
                    <p className="text-gray-600 dark:text-gray-400 text-lg">
                        AI-powered innovation at your fingertips
                    </p>
                </header>

                {/* Content Card */}
                <div className="max-w-3xl mx-auto">
                    <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl p-8 backdrop-blur-lg bg-opacity-95">
                        {idea === '…loading' ? (
                            <div className="flex items-center justify-center py-12">
                                <div className="animate-pulse text-gray-400">
                                    Generating your business idea...
                                </div>
                            </div>
                        ) : (
                            <div className="markdown-content text-gray-700 dark:text-gray-300">
                                <ReactMarkdown
                                    remarkPlugins={[remarkGfm, remarkBreaks]}
                                >
                                    {idea}
                                </ReactMarkdown>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </main>
    );
}