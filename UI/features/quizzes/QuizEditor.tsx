import { API_BASE_URL } from "../../api/clients";
// src/features/quizzes/QuizEditor.tsx
import React, { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  DragDropContext,
  Droppable,
  Draggable,
  DropResult,
} from "@hello-pangea/dnd";

import {
  fetchQuizDetailsForEditor,
  createQuiz,
  updateQuiz,
  buildQuizUpsertPayload,
  deleteQuiz,
} from "../../api/quizzes";
import { uploadFile } from "../../api/uploads";
import {
  QuizDetails,
  QuizQuestion,
  QuizChoiceOption,
  QuestionType,
} from "../../types/quiz";

type EditorMode = "create" | "edit";

// Редактируемый вопрос в UI: добавляем clientId для DnD
interface EditableQuestion extends QuizQuestion {
  clientId: string;
  /** URL аудио для вопроса. */
  audio_url?: string | null;
}

interface EditableQuiz extends Omit<QuizDetails, "questions"> {
  id?: number;
  questions: EditableQuestion[];
}

const ROUND_COLORS = [
  "#0f172a",
  "#1d4ed8",
  "#be123c",
  "#15803d",
  "#a16207",
  "#7c3aed",
  "#0891b2",
];

function createClientId() {
  return `q_${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}`;
}

function createEmptyQuestion(
  roundIndex: number,
  roundName?: string
): EditableQuestion {
  return {
    clientId: createClientId(),
    index: 1,
    round_index: roundIndex,
    round_name: roundName ?? `Тур ${roundIndex}`,
    round_color: undefined,
    text: "",
    question_type: "single_choice",
    time_limit_sec: null,
    image_url: null,
    audio_url: null,
    options: [
      { text: "", is_correct: false },
      { text: "", is_correct: false },
    ],
    points: 1,
    correct_answer_pattern: null,
  };
}

const QuizEditor: React.FC = () => {
  // NOTE: when accessed via `/quizzes/:quizId` the route parameter is
  // named `quizId` (see App.tsx).  Previously we attempted to read
  // `params.id`, which always evaluated to `undefined` and caused the
  // editor to think it was creating a new quiz.  To fix this we read
  // the correct parameter name.  It is marked optional to avoid
  // TypeScript errors when the component is rendered at `/quizzes/new`.
  const params = useParams<{ quizId?: string }>();
  const navigate = useNavigate();

  // Convert the `quizId` route parameter to a number if present.  If
  // `quizId` is undefined (e.g., when creating a new quiz), paramId will
  // also be undefined and the editor will initialize in "create" mode.
  const paramId = params.quizId ? Number(params.quizId) : undefined;
  const [mode, setMode] = useState<EditorMode>(
    paramId ? "edit" : "create"
  );
  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string>("");

  const [quiz, setQuiz] = useState<EditableQuiz>({
    id: paramId,
    name: "",
    description: "",
    questions_count: 0,
    questions: [],
  });


  const [collapsedRounds, setCollapsedRounds] = useState<Set<number>>(
    () => new Set()
  );

  // Настройки оформления (локально, пока без сохранения на бэк)
  const [appearance, setAppearance] = useState({
    roundTitleFontSize: 16, // px
    questionFontSize: 20,
    optionFontSize: 14,
    roundTitleColor: "#e5e7eb",
    questionColor: "#f9fafb",
    optionColor: "#d1d5db",
    // Тип строки: может быть "none", "paper", "noise" или путь к загруженной картинке
    roundTexture: "none" as string,
  });

  const isNew = mode === "create";

  // Внешний или пользовательский фон тура хранится в appearance.roundTexture.
  // Если appearance.roundTexture содержит строку, отличную от "none", "paper" или "noise",
  // она считается URL загруженной текстуры.

  // === Загрузка квиза для редактирования ===
  useEffect(() => {
    let cancelled = false;

    async function loadQuiz(id: number) {
      try {
        setLoading(true);
        const details = await fetchQuizDetailsForEditor(id);
        if (cancelled) return;

        const editableQuestions: EditableQuestion[] = (details.questions ?? []).map(
          (q) => ({
            ...q,
            clientId: createClientId(),
          })
        );

        setQuiz({
          id: details.id,
          name: details.name,
          description: details.description ?? "",
          questions_count:
            details.questions_count ?? editableQuestions.length,
          questions: editableQuestions,
        });

        // Если квиз содержит сохранённые настройки стиля, применяем их
        if (details.style) {
          const style: any = details.style;
          setAppearance({
            roundTitleFontSize:
              typeof style.round_title_font_size === "number"
                ? style.round_title_font_size
                : 16,
            questionFontSize:
              typeof style.question_font_size === "number"
                ? style.question_font_size
                : 20,
            optionFontSize:
              typeof style.option_font_size === "number"
                ? style.option_font_size
                : 14,
            roundTitleColor:
              style.round_title_color ?? "#e5e7eb",
            questionColor:
              style.question_color ?? "#f9fafb",
            optionColor:
              style.option_color ?? "#d1d5db",
            // Если предустановленная текстура "custom", используем custom_texture_url,
            // иначе — значение round_texture (none | paper | noise)
            roundTexture:
              style.round_texture === "custom"
                ? style.custom_texture_url ?? "none"
                : (style.round_texture as any) ?? "none",
          });
        }

        setMode("edit");
      } catch (error: any) {
        if (cancelled) return;
        setErrorMessage(
          error?.message ??
            "Не удалось загрузить квиз. Проверь подключение к серверу."
        );
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    if (paramId) {
      loadQuiz(paramId);
    } else {
      setMode("create");
      setLoading(false);
    }

    return () => {
      cancelled = true;
    };
  }, [paramId]);

  // === Группировка вопросов по турам ===
  const questionsByRound = useMemo(() => {
    const map = new Map<number, EditableQuestion[]>();
    for (const q of quiz.questions ?? []) {
      const ri = q.round_index ?? 1;
      if (!map.has(ri)) {
        map.set(ri, []);
      }
      map.get(ri)!.push(q);
    }
    return map;
  }, [quiz.questions]);

  const roundIndicesSorted = useMemo(
    () => Array.from(questionsByRound.keys()).sort((a, b) => a - b),
    [questionsByRound]
  );

  const maxRoundIndex = useMemo(() => {
    if (roundIndicesSorted.length === 0) return 0;
    return Math.max(...roundIndicesSorted);
  }, [roundIndicesSorted]);

  const roundColors = useMemo(() => Object.fromEntries(
    roundIndicesSorted.map((id, i) => [
      id, questionsByRound.get(id)?.[0]?.round_color || ROUND_COLORS[i % ROUND_COLORS.length],
    ])
  ), [roundIndicesSorted, questionsByRound]);

  // === Хелперы ===
  const updateQuestion = (
    qid: EditableQuestion,
    updater: (q: EditableQuestion) => EditableQuestion
  ) => {
    setQuiz((prev) => ({
      ...prev,
      questions: prev.questions.map((q) =>
        q.clientId === qid.clientId ? updater(q) : q
      ),
    }));
  };

  const handleNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setQuiz((prev) => ({
      ...prev,
      name: value,
    }));
  };

  const handleDescriptionChange = (
    e: React.ChangeEvent<HTMLTextAreaElement>
  ) => {
    const value = e.target.value;
    setQuiz((prev) => ({
      ...prev,
      description: value,
    }));
  };

  const handleQuestionTextChange = (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLTextAreaElement>
  ) => {
    const text = e.target.value;
    updateQuestion(question, (q) => ({ ...q, text }));
  };

  const handleQuestionTypeChange = (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLSelectElement>
  ) => {
    const value = e.target.value as QuestionType;

    updateQuestion(question, (q) => {
      let options: QuizChoiceOption[] | undefined = q.options;
      let correct_answer_pattern = q.correct_answer_pattern;

      if (value === "text") {
        options = [];
        if (!correct_answer_pattern) {
          correct_answer_pattern = "";
        }
      } else {
        if (!options || options.length === 0) {
          options = [
            { text: "", is_correct: false },
            { text: "", is_correct: false },
          ];
        }
      }

      return {
        ...q,
        question_type: value,
        options,
        correct_answer_pattern,
      };
    });
  };

  const handleTimeLimitChange = (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const raw = e.target.value;
    const num = raw === "" ? null : Number(raw);
    updateQuestion(question, (q) => ({
      ...q,
      time_limit_sec: Number.isNaN(num) ? null : num,
    }));
  };

  const handlePointsChange = (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const raw = e.target.value;
    const num = raw === "" ? 1 : Number(raw);
    updateQuestion(question, (q) => ({
      ...q,
      points: Number.isNaN(num) ? 1 : num,
    }));
  };

  const handlePatternChange = (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const value = e.target.value;
    updateQuestion(question, (q) => ({
      ...q,
      correct_answer_pattern: value,
    }));
  };

  const handleOptionTextChange = (
    question: EditableQuestion,
    optionIndex: number,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const value = e.target.value;
    updateQuestion(question, (q) => {
      const opts = (q.options ?? []).map((opt, idx) =>
        idx === optionIndex ? { ...opt, text: value } : opt
      );
      return { ...q, options: opts };
    });
  };

  const handleOptionToggleCorrect = (
    question: EditableQuestion,
    optionIndex: number
  ) => {
    updateQuestion(question, (q) => {
      let opts = q.options ?? [];
      if (q.question_type === "single_choice") {
        opts = opts.map((opt, idx) => ({
          ...opt,
          is_correct: idx === optionIndex,
        }));
      } else {
        opts = opts.map((opt, idx) =>
          idx === optionIndex
            ? { ...opt, is_correct: !opt.is_correct }
            : opt
        );
      }
      return { ...q, options: opts };
    });
  };

  /**
   * Загрузка аудио для вопроса. При выборе файла отправляем его через uploadFile
   * и сохраняем полученный URL в audio_url вопроса.
   */
  const handleAudioUpload = async (
    question: EditableQuestion,
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      // Поддерживаем только аудио форматы
      const allowed = ["audio/mpeg", "audio/mp3", "audio/wav", "audio/ogg", "audio/x-m4a", "audio/aac", "audio/m4a"];
      if (!allowed.includes(file.type)) {
        alert("Поддерживаются только аудиофайлы (mp3, wav, ogg, m4a)");
        return;
      }
      const result: any = await uploadFile(file);
      const url = result?.url || result?.file || result?.path || null;
      if (url) {
        updateQuestion(question, (q) => ({ ...q, audio_url: url }));
      }
    } catch (err: any) {
      console.error("Не удалось загрузить аудио", err);
      alert(err?.message || "Не удалось загрузить аудио");
    } finally {
      // сбрасываем value, чтобы можно было выбрать тот же файл снова
      e.target.value = "";
    }
  };

  const handleAddOption = (question: EditableQuestion) => {
    updateQuestion(question, (q) => {
      const opts = q.options ?? [];
      return {
        ...q,
        options: [...opts, { text: "", is_correct: false }],
      };
    });
  };

  const handleRemoveOption = (
    question: EditableQuestion,
    optionIndex: number
  ) => {
    updateQuestion(question, (q) => {
      const opts = (q.options ?? []).filter(
        (_opt, idx) => idx !== optionIndex
      );
      return { ...q, options: opts };
    });
  };

  const handleAddRound = () => {
    const newRoundIndex = maxRoundIndex + 1 || 1;
    const newQuestion = createEmptyQuestion(newRoundIndex);

    setQuiz((prev) => ({
      ...prev,
      questions: [...prev.questions, newQuestion],
      questions_count: prev.questions.length + 1,
    }));
  };

  /**
   * Загрузка пользовательской текстуры для фона тура.
   * При выборе файла отправляем его на бэк, получаем URL и сохраняем
   * в appearance.roundTexture. Поддерживаются форматы PNG/JPG/JPEG/WEBP.
   */
  const handleTextureUpload = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const resp = await uploadFile(file);
      if (resp && resp.url) {
        setAppearance((prev) => ({
          ...prev,
          roundTexture: resp.url,
        }));
      }
    } catch (err: any) {
      alert(
        err?.message ??
          "Не удалось загрузить файл. Убедитесь, что формат поддерживается."
      );
    } finally {
      // Сбрасываем value, чтобы можно было загрузить тот же файл снова
      (e.target as HTMLInputElement).value = "";
    }
  };

  /**
   * Переместить тур вверх (уменьшить его индекс). Меняем round_index
   * вопросов текущего тура и предыдущего тура местами. Также обновляем
   * collapsedRounds, чтобы сохранить состояние сворачивания.
   */
  const handleMoveRoundUp = (roundIndex: number) => {
    const sorted = roundIndicesSorted;
    const idx = sorted.indexOf(roundIndex);
    if (idx <= 0) return;
    const prevRoundIndex = sorted[idx - 1];
    setQuiz((prev) => {
      const newQuestions = prev.questions.map((q) => {
        if (q.round_index === roundIndex) {
          return { ...q, round_index: prevRoundIndex };
        }
        if (q.round_index === prevRoundIndex) {
          return { ...q, round_index: roundIndex };
        }
        return q;
      });
      return { ...prev, questions: newQuestions };
    });
    setCollapsedRounds((prev) => {
      const next = new Set<number>();
      prev.forEach((ri) => {
        if (ri === roundIndex) next.add(prevRoundIndex);
        else if (ri === prevRoundIndex) next.add(roundIndex);
        else next.add(ri);
      });
      return next;
    });
  };

  /**
   * Переместить тур вниз (увеличить его индекс). Меняем indices текущего и следующего тура.
   */
  const handleMoveRoundDown = (roundIndex: number) => {
    const sorted = roundIndicesSorted;
    const idx = sorted.indexOf(roundIndex);
    if (idx === -1 || idx >= sorted.length - 1) return;
    const nextRoundIndex = sorted[idx + 1];
    setQuiz((prev) => {
      const newQuestions = prev.questions.map((q) => {
        if (q.round_index === roundIndex) {
          return { ...q, round_index: nextRoundIndex };
        }
        if (q.round_index === nextRoundIndex) {
          return { ...q, round_index: roundIndex };
        }
        return q;
      });
      return { ...prev, questions: newQuestions };
    });
    setCollapsedRounds((prev) => {
      const next = new Set<number>();
      prev.forEach((ri) => {
        if (ri === roundIndex) next.add(nextRoundIndex);
        else if (ri === nextRoundIndex) next.add(roundIndex);
        else next.add(ri);
      });
      return next;
    });
  };

  /**
   * Добавить новый тур сразу после указанного. Увеличиваем индексы туров
   * после него на 1 и создаём пустой вопрос в новом туре (индекс +1).
   */
  const handleAddRoundAfter = (roundIndex: number) => {
    setQuiz((prev) => {
      const shiftedQuestions = prev.questions.map((q) => {
        if ((q.round_index ?? 1) > roundIndex) {
          return { ...q, round_index: (q.round_index ?? 1) + 1 };
        }
        return q;
      });
      const newRoundIndex = roundIndex + 1;
      const newQuestion = createEmptyQuestion(newRoundIndex);
      return {
        ...prev,
        questions: [...shiftedQuestions, newQuestion],
        questions_count: prev.questions.length + 1,
      };
    });
    // обновляем состояние сворачивания: смещаем индексы > roundIndex на 1
    setCollapsedRounds((prev) => {
      const next = new Set<number>();
      prev.forEach((ri) => {
        if (ri > roundIndex) next.add(ri + 1);
        else next.add(ri);
      });
      return next;
    });
  };

  const handleDeleteRound = (roundIndex: number) => {
	  const roundQuestions = questionsByRound.get(roundIndex) ?? [];
	  if (roundQuestions.length === 0) return;

	  const name = roundQuestions[0]?.round_name ?? `Тур ${roundIndex}`;
	  if (
		!window.confirm(
		  `Удалить тур "${name}" (Тур ${roundIndex}) и все вопросы внутри? Это действие нельзя отменить.`
		)
	  ) {
		return;
	  }

	  setQuiz((prev) => {
		// 1) удаляем вопросы тура
		let remaining = prev.questions.filter((q) => (q.round_index ?? 1) !== roundIndex);

		// 2) сдвигаем индексы туров выше удалённого на -1
		remaining = remaining.map((q) => {
		  const ri = q.round_index ?? 1;
		  if (ri > roundIndex) return { ...q, round_index: ri - 1 };
		  return q;
		});

		return {
		  ...prev,
		  questions: remaining,
		  questions_count: remaining.length,
		};
	  });

	  // 3) поправить collapsedRounds (сдвиг индексов)
	  setCollapsedRounds((prev) => {
		const next = new Set<number>();
		prev.forEach((ri) => {
		  if (ri === roundIndex) return;        // удалён
		  if (ri > roundIndex) next.add(ri - 1);
		  else next.add(ri);
		});
		return next;
	  });
	};


  const handleAddQuestionInRound = (roundIndex: number) => {
    const roundQuestions = questionsByRound.get(roundIndex) ?? [];
    const roundName =
      roundQuestions[0]?.round_name ?? `Тур ${roundIndex}`;

    const newQuestion = createEmptyQuestion(roundIndex, roundName);

    setQuiz((prev) => ({
      ...prev,
      questions: [...prev.questions, newQuestion],
      questions_count: prev.questions.length + 1,
    }));
  };

  const handleDeleteQuestion = (question: EditableQuestion) => {
    if (
      !window.confirm(
        "Удалить вопрос? Это действие нельзя будет отменить."
      )
    ) {
      return;
    }

    setQuiz((prev) => {
      const next = prev.questions.filter(
        (q) => q.clientId !== question.clientId
      );
      return {
        ...prev,
        questions: next,
        questions_count: next.length,
      };
    });
  };

  const handleMoveQuestionUp = (question: EditableQuestion) => {
    setQuiz((prev) => {
      const arr = [...prev.questions];
      const idx = arr.findIndex((q) => q.clientId === question.clientId);
      if (idx <= 0) return prev;
      [arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]];
      return { ...prev, questions: arr };
    });
  };

  const handleMoveQuestionDown = (question: EditableQuestion) => {
    setQuiz((prev) => {
      const arr = [...prev.questions];
      const idx = arr.findIndex((q) => q.clientId === question.clientId);
      if (idx === -1 || idx >= arr.length - 1) return prev;
      [arr[idx], arr[idx + 1]] = [arr[idx + 1], arr[idx]];
      return { ...prev, questions: arr };
    });
  };

  const handleCloneQuestion = (question: EditableQuestion) => {
    setQuiz((prev) => {
      const arr = [...prev.questions];
      const idx = arr.findIndex((q) => q.clientId === question.clientId);
      if (idx === -1) return prev;

      const clone: EditableQuestion = {
        ...question,
        clientId: createClientId(),
        id: undefined,
        options: question.options
          ? question.options.map((o) => ({ ...o }))
          : [],
      };

      arr.splice(idx + 1, 0, clone);

      return {
        ...prev,
        questions: arr,
        questions_count: arr.length,
      };
    });
  };

  const toggleRoundCollapsed = (roundIndex: number) => {
    setCollapsedRounds((prev) => {
      const next = new Set(prev);
      if (next.has(roundIndex)) {
        next.delete(roundIndex);
      } else {
        next.add(roundIndex);
      }
      return next;
    });
  };

  // === Drag’n’drop ===
  const handleDragEnd = (result: DropResult) => {
    const { source, destination } = result;

    if (!destination) return;
    if (
      source.droppableId === destination.droppableId &&
      source.index === destination.index
    ) {
      return;
    }

    const parseRoundIndex = (droppableId: string): number => {
      const parts = droppableId.split("-");
      const last = parts[parts.length - 1];
      const n = Number(last);
      return Number.isNaN(n) ? 1 : n;
    };

    const sourceRound = parseRoundIndex(source.droppableId);
    const destRound = parseRoundIndex(destination.droppableId);

    setQuiz((prev) => {
      const groups = new Map<number, EditableQuestion[]>();
      for (const q of prev.questions) {
        const ri = q.round_index ?? 1;
        if (!groups.has(ri)) groups.set(ri, []);
        groups.get(ri)!.push(q);
      }

      const sourceList = groups.get(sourceRound) ?? [];
      const [moved] = sourceList.splice(source.index, 1);
      if (!moved) return prev;

      moved.round_index = destRound;

      const destList =
        sourceRound === destRound
          ? sourceList
          : groups.get(destRound) ?? [];

      destList.splice(destination.index, 0, moved);

      groups.set(sourceRound, sourceList);
      groups.set(destRound, destList);

      const newQuestions: EditableQuestion[] = [];
      const keys = Array.from(groups.keys()).sort((a, b) => a - b);
      for (const ri of keys) {
        for (const q of groups.get(ri) ?? []) {
          newQuestions.push(q);
        }
      }

      return {
        ...prev,
        questions: newQuestions,
      };
    });
  };

  const handleSave = async () => {
    if (!quiz.name.trim()) {
      setErrorMessage("У квиза должно быть название.");
      return;
    }

    if (!quiz.questions || quiz.questions.length === 0) {
      setErrorMessage("В квизе должен быть хотя бы один вопрос.");
      return;
    }

    setSaving(true);
    setErrorMessage("");

    try {
      const payload = buildQuizUpsertPayload({
        name: quiz.name,
        description: quiz.description ?? null,
        questions: quiz.questions.map(q => ({...q, round_color: roundColors[q.round_index]})),
      });

      // Добавляем настройки стиля, сохранённые в редакторе, в payload. Сервер
      // ожидает поля в snake_case, поэтому маппируем их от appearance.
      // Сформировать объект style для отправки на сервер.  Если
      // appearance.roundTexture содержит пользовательский путь, то round_texture
      // отправляется как "custom", а custom_texture_url — путь.  В противном
      // случае round_texture равен одному из предустановленных значений (none/paper/noise).
      const tex = appearance.roundTexture;
      const style: any = {
        round_title_font_size: appearance.roundTitleFontSize,
        round_title_color: appearance.roundTitleColor,
        question_font_size: appearance.questionFontSize,
        question_color: appearance.questionColor,
        option_font_size: appearance.optionFontSize,
        option_color: appearance.optionColor,
      };
      if (tex && tex !== "none" && tex !== "paper" && tex !== "noise") {
        style.round_texture = "custom";
        style.custom_texture_url = tex;
      } else {
        style.round_texture = tex ?? "none";
      }
      // Присваиваем style на payload; тип QuizUpsertPayload допускает style
      (payload as any).style = style;

      if (isNew) {
        const saved = await createQuiz(payload);
        // After creating a quiz, redirect the editor to the quiz editing page.
        // The correct route is `/quizzes/:quizId` (see App.tsx), not `/quizzes/:quizId/edit`.
        navigate(`/quizzes/${saved.id}`, { replace: true });
      } else if (quiz.id != null) {
        // For existing quizzes simply update via PUT and stay on the same page.
        const saved = await updateQuiz(quiz.id, payload);
        // Keep server IDs for newly added questions and choices on subsequent saves.
        setQuiz(prev => ({
          ...prev,
          questions: prev.questions.map(q => {
            const group = quiz.questions.filter(item => item.round_index === q.round_index);
            const position = group.findIndex(item => item.clientId === q.clientId);
            const stored = saved.questions.filter(item => item.round_index === q.round_index)[position];
            if (!stored) return q;
            return { ...q, id: stored.id, options: q.options?.map((opt, i) => ({
              ...opt, id: stored.options?.[i]?.id,
            })) };
          }),
        }));
      } else {
        throw new Error("Неизвестный режим сохранения.");
      }

      setErrorMessage("");
    } catch (error: any) {
      setErrorMessage(
        error?.message ?? "Не удалось сохранить квиз. Проверь данные."
      );
    } finally {
      setSaving(false);
    }
  };

  /**
   * Удалить квиз целиком. Предлагаем подтверждение. После успешного
   * удаления переходим на список квизов. Работает только для существующих
   * квизов (mode === "edit").
   */
  const handleDeleteQuiz = async () => {
    if (!quiz.id) return;
    if (
      !window.confirm(
        "Удалить этот квиз? Это действие нельзя будет отменить."
      )
    ) {
      return;
    }
    try {
      // Можно установить saving, чтобы заблокировать кнопку, но
      // используем существующий saving, чтобы не усложнять состояние
      setSaving(true);
      await deleteQuiz(quiz.id);
      // После удаления возвращаемся к списку квизов
      navigate("/quizzes", { replace: true });
    } catch (e: any) {
      setErrorMessage(
        e?.message ?? "Не удалось удалить квиз. Попробуйте ещё раз."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleCancel = () => {
    // При отмене возвращаемся к списку квизов.  Используем полный переход
    // через window.location.assign, чтобы гарантировать размонтирование компонента.
    navigate("/quizzes", { replace: true });
    // также принудительно меняем адрес страницы, чтобы избавиться от состояния редактора
    if (typeof window !== "undefined") {
      window.location.assign("/quizzes");
    }
  };

  // === Рендер ===
  if (loading) {
    return (
      <div className="quiz-editor">
        <div className="quiz-editor__header">
          <h1>Редактор квиза</h1>
        </div>
        <p>Загрузка...</p>
      </div>
    );
  }

  return (
    <div className="quiz-editor">
      <div className="quiz-editor__header">
        <h1>{isNew ? "Создание квиза" : "Редактирование квиза"}</h1>

        <div className="quiz-editor__actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleCancel}
            disabled={saving}
          >
            Назад
          </button>
          {/* Кнопка удаления отображается только при редактировании существующего квиза */}
          {!isNew && (
            <button
              type="button"
              className="btn btn-danger"
              onClick={handleDeleteQuiz}
              disabled={saving}
            >
              Удалить
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleSave}
            disabled={saving}
          >
            {saving ? "Сохранение..." : "Сохранить квиз"}
          </button>
        </div>
      </div>

      {errorMessage && (
        <div className="alert alert-error" style={{ marginBottom: 16 }}>
          {errorMessage}
        </div>
      )}

      <div className="quiz-editor__meta">
        <div className="form-field">
          <label>Название квиза</label>
          <input
            type="text"
            value={quiz.name}
            onChange={handleNameChange}
            placeholder="Введите название квиза"
          />
        </div>

        <div className="form-field">
          <label>Описание</label>
          <textarea
            value={quiz.description ?? ""}
            onChange={handleDescriptionChange}
            placeholder="Краткое описание квиза"
            rows={3}
          />
        </div>
      </div>

      <div className="quiz-editor__rounds-header">
        <h2>Туры и вопросы</h2>
        <button
          type="button"
          className="btn btn-outline"
          onClick={handleAddRound}
        >
          Добавить новый тур
        </button>
      </div>

      {/* ПАНЕЛЬ ОФОРМЛЕНИЯ */}
      <div className="quiz-editor__appearance">
        <div className="quiz-editor__appearance-group">
          <div className="form-field">
            <label>Размер заголовка тура (px)</label>
            <input
              type="number"
              min={10}
              max={40}
              value={appearance.roundTitleFontSize}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  roundTitleFontSize:
                    Number(e.target.value) || 16,
                }))
              }
            />
          </div>
          <div className="form-field">
            <label>Цвет заголовка тура</label>
            <input
              type="color"
              value={appearance.roundTitleColor}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  roundTitleColor: e.target.value,
                }))
              }
            />
          </div>
          <div className="form-field">
            <label>Текстура фона тура</label>
            <select
              value={appearance.roundTexture}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  roundTexture: e.target.value,
                }))
              }
            >
              <option value="none">Без текстуры</option>
              <option value="paper">Бумага</option>
              <option value="noise">Шум</option>
            </select>
          </div>
          {/* Загрузка собственной текстуры */}
          <div className="form-field">
            <label>Загрузить текстуру (PNG/JPG/JPEG/WEBP)</label>
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.webp"
              onChange={handleTextureUpload}
            />
            {appearance.roundTexture &&
              appearance.roundTexture.startsWith("/static/") && (
                <div style={{ fontSize: 12, opacity: 0.7 }}>
                  Загружено: {appearance.roundTexture}
                </div>
              )}
          </div>
        </div>

        <div className="quiz-editor__appearance-group">
          <div className="form-field">
            <label>Размер текста вопроса (px)</label>
            <input
              type="number"
              min={12}
              max={40}
              value={appearance.questionFontSize}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  questionFontSize:
                    Number(e.target.value) || 20,
                }))
              }
            />
          </div>
          <div className="form-field">
            <label>Цвет текста вопроса</label>
            <input
              type="color"
              value={appearance.questionColor}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  questionColor: e.target.value,
                }))
              }
            />
          </div>
        </div>

        <div className="quiz-editor__appearance-group">
          <div className="form-field">
            <label>Размер текста ответа (px)</label>
            <input
              type="number"
              min={10}
              max={32}
              value={appearance.optionFontSize}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  optionFontSize:
                    Number(e.target.value) || 14,
                }))
              }
            />
          </div>
          <div className="form-field">
            <label>Цвет текста ответа</label>
            <input
              type="color"
              value={appearance.optionColor}
              onChange={(e) =>
                setAppearance((prev) => ({
                  ...prev,
                  optionColor: e.target.value,
                }))
              }
            />
          </div>
        </div>
      </div>

      {roundIndicesSorted.length === 0 && (
        <div className="empty-state">
          <p>Пока нет ни одного вопроса.</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleAddRound}
          >
            Создать первый тур
          </button>
        </div>
      )}

      <DragDropContext onDragEnd={handleDragEnd}>
        <div className="quiz-editor__rounds">
          {roundIndicesSorted.map((roundIndex) => {
            const questions = questionsByRound.get(roundIndex) ?? [];
            const color = roundColors[roundIndex] ?? "#0f172a";
            const collapsed = collapsedRounds.has(roundIndex);
            const roundName =
              questions[0]?.round_name ?? `Тур ${roundIndex}`;

            return (
              <div className="round-block" key={roundIndex}>
                <div
                  className="round-block__header"
                  style={{
                    borderLeft: `4px solid ${color}`,
                    fontSize: appearance.roundTitleFontSize,
                    color: appearance.roundTitleColor,
                    backgroundImage: (() => {
                      const tex = appearance.roundTexture;
                      if (!tex || tex === "none") return undefined;
                      if (tex === "paper") {
                        return "linear-gradient(135deg, rgba(148,163,184,0.12), transparent 40%), radial-gradient(circle at top, rgba(148,163,184,0.28), transparent 60%)";
                      }
                      if (tex === "noise") {
                        return "radial-gradient(circle at top, rgba(30,64,175,0.22), transparent 60%), repeating-linear-gradient(45deg, rgba(15,23,42,0.35) 0, rgba(15,23,42,0.35) 1px, transparent 1px, transparent 3px)";
                      }
                      // Иначе считаем, что это URL пользовательской текстуры
                      return `url("${new URL(tex, API_BASE_URL).href}")`;
                    })(),
                    // Для пользовательских текстур устанавливаем размер и позицию
                    backgroundSize: (() => {
                      const tex = appearance.roundTexture;
                      return tex && tex !== "none" && tex !== "paper" && tex !== "noise"
                        ? "cover"
                        : undefined;
                    })(),
                    backgroundPosition: (() => {
                      const tex = appearance.roundTexture;
                      return tex && tex !== "none" && tex !== "paper" && tex !== "noise"
                        ? "center"
                        : undefined;
                    })(),
                  }}
                >
				<button
				  type="button"
				  className="btn btn-xs btn-danger"
				  onClick={() => handleDeleteRound(roundIndex)}
				>
				  Удалить тур
				</button>
                  <button
                    type="button"
                    className="round-block__toggle"
                    onClick={() => toggleRoundCollapsed(roundIndex)}
                  >
                    {collapsed ? "▸" : "▾"}
                  </button>

                  <div className="round-block__title">
                    <span className="round-block__badge">
                      Тур {roundIndex}
                    </span>
                    <input
                      type="text"
                      value={roundName}
                      onChange={(e) => {
                        const value = e.target.value;
                        setQuiz((prev) => ({
                          ...prev,
                          questions: prev.questions.map((q) =>
                            q.round_index === roundIndex
                              ? { ...q, round_name: value }
                              : q
                          ),
                        }));
                      }}
                      placeholder={`Название тура ${roundIndex}`}
                    />
                  </div>

                  {/* Кнопки для перемещения тура и добавления вопроса */}
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => handleMoveRoundUp(roundIndex)}
                    disabled={roundIndicesSorted.indexOf(roundIndex) === 0}
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="btn btn-xs"
                    onClick={() => handleMoveRoundDown(roundIndex)}
                    disabled={
                      roundIndicesSorted.indexOf(roundIndex) ===
                      roundIndicesSorted.length - 1
                    }
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-outline"
                    onClick={() => handleAddQuestionInRound(roundIndex)}
                  >
                    Добавить вопрос в тур
                  </button>
                </div>

                <Droppable droppableId={`round-${roundIndex}`}>
                  {(provided) => (
                    <div
                      ref={provided.innerRef}
                      {...provided.droppableProps}
                      className="round-block__questions"
                    >
                      {!collapsed &&
                        questions.map((q, idx) => (
                          <Draggable
                            key={q.clientId}
                            draggableId={q.clientId}
                            index={idx}
                          >
                            {(dragProvided) => (
                              <div
                                className={
                                  // Добавляем класс question-card--invalid, если у вопроса нет корректного ответа.
                                  (() => {
                                    const invalid = q.question_type === "text"
                                      ? !q.correct_answer_pattern?.trim()
                                      : !(
                                          (q.options ?? []).some(
                                            (opt) => opt.is_correct
                                          )
                                        );
                                    return (
                                      "question-card" + (invalid ? " question-card--invalid" : "")
                                    );
                                  })()
                                }
                                ref={dragProvided.innerRef}
                                {...dragProvided.draggableProps}
                              >
                                <div className="question-card__header">
                                  <div className="question-card__title">
                                    <span
                                      className="question-card__drag-handle"
                                      {...dragProvided.dragHandleProps}
                                    >
                                      ⋮⋮
                                    </span>
                                    <span className="question-card__index">
                                      {idx + 1}.
                                    </span>
                                    <span>Вопрос</span>
                                  </div>

                                  <div className="question-card__controls">
                                    <button
                                      type="button"
                                      className="btn btn-xs"
                                      onClick={() =>
                                        handleMoveQuestionUp(q)
                                      }
                                    >
                                      ↑
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-xs"
                                      onClick={() =>
                                        handleMoveQuestionDown(q)
                                      }
                                    >
                                      ↓
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-xs"
                                      onClick={() =>
                                        handleCloneQuestion(q)
                                      }
                                    >
                                      Дублировать
                                    </button>
                                    <button
                                      type="button"
                                      className="btn btn-xs btn-danger"
                                      onClick={() =>
                                        handleDeleteQuestion(q)
                                      }
                                    >
                                      Удалить
                                    </button>
                                  </div>
                                </div>

                                <div className="question-card__body">
                                  <div className="form-field">
                                    <label>Текст вопроса</label>
                                    <textarea
                                      value={q.text}
                                      onChange={(e) =>
                                        handleQuestionTextChange(q, e)
                                      }
                                      rows={3}
                                      style={{
                                        fontSize:
                                          appearance.questionFontSize,
                                        color: appearance.questionColor,
                                      }}
                                    />
                                  </div>

                                  <div className="question-card__row">
                                    <div className="form-field">
                                      <label>Тип вопроса</label>
                                      <select
                                        value={q.question_type}
                                        onChange={(e) =>
                                          handleQuestionTypeChange(q, e)
                                        }
                                      >
                                        <option value="single_choice">
                                          Один вариант
                                        </option>
                                        <option value="multiple_choice">
                                          Несколько вариантов
                                        </option>
                                        <option value="text">
                                          Текстовый ответ
                                        </option>
                                      </select>
                                    </div>

                                    <div className="form-field">
                                      <label>Лимит времени (сек)</label>
                                      <input
                                        type="number"
                                        min={0}
                                        value={q.time_limit_sec ?? ""}
                                        onChange={(e) =>
                                          handleTimeLimitChange(q, e)
                                        }
                                      />
                                    </div>

                                    <div className="form-field">
                                      <label>Очки за вопрос</label>
                                      <input
                                        type="number"
                                        min={0}
                                        value={q.points ?? 1}
                                        onChange={(e) =>
                                          handlePointsChange(q, e)
                                        }
                                      />
                                    </div>
                                  </div>

                                  {q.question_type === "text" && (
                                    <div className="form-field">
                                      <label>
                                        Паттерн правильного ответа
                                        (regex, сравнение в lower-case)
                                      </label>
                                      <input
                                        type="text"
                                        value={
                                          q.correct_answer_pattern ??
                                          ""
                                        }
                                        onChange={(e) =>
                                          handlePatternChange(q, e)
                                        }
                                        placeholder="например: ^berlin$"
                                      />
                                    </div>
                                  )}

                                  {/* Загрузка аудио для вопроса */}
                                  <div className="form-field">
                                    <label>
                                      Аудио (необязательно)
                                    </label>
                                    <input
                                      type="file"
                                      accept=".mp3,.wav,.ogg,.m4a,.aac"
                                      onChange={(e) => handleAudioUpload(q, e)}
                                    />
                                    {q.audio_url && (
                                      <div className="audio-preview" style={{ marginTop: 4 }}>
                                        <a
                                          href={new URL(q.audio_url, API_BASE_URL).href}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          style={{ marginRight: 8 }}
                                        >
                                          Прослушать / скачать
                                        </a>
                                        <button
                                          type="button"
                                          className="btn btn-xs btn-danger"
                                          onClick={() =>
                                            updateQuestion(q, (qq) => ({
                                              ...qq,
                                              audio_url: null,
                                            }))
                                          }
                                        >
                                          ✕
                                        </button>
                                      </div>
                                    )}
                                  </div>

                                  {(q.question_type === "single_choice" ||
                                    q.question_type ===
                                      "multiple_choice") && (
                                    <div className="question-card__options">
                                      <div className="question-card__options-header">
                                        <span>
                                          Варианты ответа
                                        </span>
                                        <button
                                          type="button"
                                          className="btn btn-xs btn-outline"
                                          onClick={() =>
                                            handleAddOption(q)
                                          }
                                        >
                                          Добавить вариант
                                        </button>
                                      </div>

                                      {(q.options ?? []).map(
                                        (opt, optIdx) => (
                                          <div
                                            className="question-card__option"
                                            key={optIdx}
                                          >
                                            <input
                                              type="text"
                                              value={opt.text}
                                              onChange={(e) =>
                                                handleOptionTextChange(
                                                  q,
                                                  optIdx,
                                                  e
                                                )
                                              }
                                              placeholder={`Вариант ${
                                                optIdx + 1
                                              }`}
                                              style={{
                                                fontSize:
                                                  appearance.optionFontSize,
                                                color:
                                                  appearance.optionColor,
                                              }}
                                            />
                                            <label className="checkbox-inline">
                                              <input
                                                type={
                                                  q.question_type ===
                                                  "single_choice"
                                                    ? "radio"
                                                    : "checkbox"
                                                }
                                                checked={
                                                  !!opt.is_correct
                                                }
                                                onChange={() =>
                                                  handleOptionToggleCorrect(
                                                    q,
                                                    optIdx
                                                  )
                                                }
                                              />
                                              <span>
                                                Правильный
                                              </span>
                                            </label>
                                            <button
                                              type="button"
                                              className="btn btn-xs btn-danger"
                                              onClick={() =>
                                                handleRemoveOption(
                                                  q,
                                                  optIdx
                                                )
                                              }
                                            >
                                              ✕
                                            </button>
                                          </div>
                                        )
                                      )}
                                    </div>
                                  )}
                                </div>
                              </div>
                            )}
                          </Draggable>
                        ))}
                      {provided.placeholder}
                    </div>
                  )}
                </Droppable>
                {/* Кнопка для добавления нового тура сразу после текущего */}
                <div style={{ padding: '4px 10px' }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-outline"
                    onClick={() => handleAddRoundAfter(roundIndex)}
                  >
                    + Новый тур
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </DragDropContext>
    </div>
  );
};

export default QuizEditor;
