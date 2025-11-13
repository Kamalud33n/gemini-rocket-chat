import json
import os
from pathlib import Path
from typing import List
import numpy as np
from numpy.linalg import norm

from langchain_core.documents import Document
from langchain_text_splitters import CharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.chains import RetrievalQA
from langchain_core.prompts import PromptTemplate
import google.generativeai as genai

from config.settings import settings

class RAGSystem:
    def __init__(self):
        self.embeddings = None
        self.vector_db = None
        self.qa_chain = None
        self.llm = None
        
        # System prompt for RAG responses
        self.system_prompt = """
        You are a Smackcoders AI Agent designed to assist customers with their inquiries. 
        You are helpful, professional, and knowledgeable about the company's products and services.
        Keep your responses concise and to the point while being thorough enough to answer the question properly
        Guidelines for your responses:
        """

    def flatten_json_to_docs(self, data, parent_key=""):
        """Convert JSON data into LangChain Documents"""
        docs = []

        if isinstance(data, dict):
            for key, value in data.items():
                full_key = f"{parent_key} > {key}" if parent_key else key
                docs.extend(self.flatten_json_to_docs(value, full_key))
        elif isinstance(data, list):
            for idx, item in enumerate(data):
                full_key = f"{parent_key} [{idx}]"
                docs.extend(self.flatten_json_to_docs(item, full_key))
        else:
            content = f"{parent_key}: {data}"
            docs.append(Document(page_content=content, metadata={"source": parent_key}))
        return docs

    def load_documents_from_json(self, json_path):
        """Load documents from JSON file"""
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return self.flatten_json_to_docs(data)

    def initialize_rag_system(self):
        """Initialize the RAG system with embeddings, vector store, and Gemini LLM"""
        print(" Loading JSON documents for RAG...")
        docs = self.load_documents_from_json(settings.JSON_KNOWLEDGE_PATH)
        if not docs:
            print(" No documents loaded for RAG.")
            return False
        
        print(f" Loaded {len(docs)} documents for RAG.")

        print("🔎 Loading embedding model for RAG...")
        try:
            self.embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        except Exception as e:
            print(f" Error loading embedding model: {e}")
            return False

        # Create or load FAISS index
        splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
        split_docs = splitter.split_documents(docs)

        os.makedirs(settings.FAISS_DATA_PATH, exist_ok=True)

        if Path(settings.FAISS_DATA_PATH).exists() and (Path(settings.FAISS_DATA_PATH) / "index.faiss").exists():
            print(" Loading FAISS index from disk...")
            try:
                self.vector_db = FAISS.load_local(
                    folder_path=settings.FAISS_DATA_PATH,
                    embeddings=self.embeddings,
                    allow_dangerous_deserialization=True,
                )
            except Exception as e:
                print(f" Error loading FAISS index: {e}")
                return False
        else:
            print("🔨 Creating new FAISS index...")
            try:
                self.vector_db = FAISS.from_documents(split_docs, self.embeddings)
                print(" Saving FAISS index to disk...")
                self.vector_db.save_local(folder_path=settings.FAISS_DATA_PATH)
            except Exception as e:
                print(f" Error creating FAISS index: {e}")
                return False

        print(" Initializing Gemini LLM for RAG...")
        try:
            self.llm = ChatGoogleGenerativeAI(
                google_api_key=settings.GEMINI_API_KEY,
                model="models/gemini-2.5-flash",
                temperature=0.7,
                max_tokens=500
            )
        except Exception as e:
            print(f" Error initializing Gemini LLM: {e}")
            return False

        # Create retrieval QA chain with better prompt tuning
        retriever = self.vector_db.as_retriever(search_kwargs={"k": 3})
        
        prompt_template = """You are Smackbot, the official AI Agent for Smackcoders. 
        
Context: {context}

Question: {question}

Answer concisely and professionally:"""
        
        PROMPT = PromptTemplate(
            template=prompt_template, input_variables=["context", "question"]
        )
        
        self.qa_chain = RetrievalQA.from_chain_type(
            llm=self.llm,
            retriever=retriever,
            chain_type="stuff",
            chain_type_kwargs={"prompt": PROMPT},
            return_source_documents=False
        )
        
        print(" RAG system initialized successfully with Gemini!")
        return True

    async def get_rag_response(self, question: str) -> str:
        """Get response from RAG system with professional formatting using Gemini"""
        if not all([self.embeddings, self.vector_db, self.qa_chain]):
            return "I'm experiencing technical difficulties with my knowledge system. Please try again later."
        
        try:
            # Check similarity threshold
            question_embedding = self.embeddings.embed_query(question)
            question_embedding_np = np.array(question_embedding).reshape(1, -1)
            question_embedding_np /= norm(question_embedding_np, axis=1, keepdims=True)

            distances, _ = self.vector_db.index.search(question_embedding_np.astype("float32"), k=1)
            l2_distance = distances[0][0]
            similarity = 1 - l2_distance / 2

            print(f"RAG similarity score: {similarity:.3f}")

            if similarity < settings.SIMILARITY_THRESHOLD:
                return "I don't have enough information to answer that question based on my knowledge base. Please contact our support team for assistance."

            # Create enhanced prompt with system instructions
            enhanced_prompt = f"""
            {self.system_prompt}
            
            Customer Question: {question}
            
            Please provide a concise, professional response focusing only on the main content:
            """
            
            # Get answer from RAG system with enhanced prompt
            answer = self.qa_chain.invoke({"query": enhanced_prompt})
            response_text = answer["result"]
            
            # Post-process the response to ensure it's concise
            return self.make_response_concise(response_text)
            
        except Exception as e:
            print(f" Error in RAG response: {e}")
            return "I encountered an error while processing your question. Please try again or contact support."

    def make_response_concise(self, response: str) -> str:
        """Ensure the response is concise and professional"""
        response = response.strip()
        
        fluff_phrases = [
            "certainly!", "of course!", "i'd be happy to", "that's a great question", 
            "let me tell you", "basically,", "essentially,", "hey there!", "hello!", 
            "thanks for asking", "wonderful question", "awesome question"
        ]
        
        for phrase in fluff_phrases:
            response = response.replace(phrase, "").replace(phrase.title(), "")
        
        if response:
            response = response[0].upper() + response[1:]
            if not response.endswith(('.', '!', '?')):
                response += '.'
        
        sentences = response.split('. ')
        if len(sentences) > 3:
            response = '. '.join(sentences[:3]) + '.'
        
        response = ' '.join(response.split())
        
        return response

# Global RAG instance
rag_system = RAGSystem()