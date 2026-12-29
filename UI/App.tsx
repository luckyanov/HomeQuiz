import React from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import Layout from "./components/Layout";
import SessionsOverview from "./features/sessions/SessionsOverview";
import SessionControlView from "./features/sessions/SessionControlView";
import PresentationView from "./features/presentation/PresentationView";
import QuizzesList from "./features/quizzes/QuizzesList";
import QuizEditor from "./features/quizzes/QuizEditor";
import QuizPreview from "./features/quizzes/QuizPreview";


const App: React.FC = () => {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Navigate to="/sessions" replace />} />
        <Route path="/sessions" element={<SessionsOverview />} />
        <Route path="/sessions/:sessionId" element={<SessionControlView />} />
        <Route
          path="/presentation/:sessionId"
          element={<PresentationView />}
        />

        <Route path="/quizzes" 			element={<QuizzesList />} />
        <Route path="/quizzes/new" 		element={<QuizEditor key="new" />} />
        <Route path="/quizzes/:quizId" 			element={<QuizEditor key="edit" />} />
		<Route path="/quizzes/:quizId/preview" 	element={<QuizPreview />} />


        {/* Фолбэк */}
        <Route path="*" element={<div>404 — тут пока пусто</div>} />
      </Routes>
    </Layout>
  );
};

export default App;
