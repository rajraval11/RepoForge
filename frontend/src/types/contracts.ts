export type TwinType = 'loss_manifold' | 'optimization_landscape' | 'spectral_stability';

export type WorkspaceTab =
  | 'launchpad'
  | 'workbench'
  | 'digital-twin'
  | 'lab-bench'
  | 'passport-arena';

export type RunStatus = 'completed' | 'partial' | 'failed' | 'running' | 'cancelled';

export type ClaimVerdict = 'VERIFIED' | 'PARTIAL' | 'CONTRADICTED' | 'UNTESTED';

export type TestStatus = 'PASSED' | 'FAILED' | 'SKIPPED' | 'ERROR';

export type RootCauseCategory =
  | 'EQUATION_MISMATCH'
  | 'SYNTAX_OR_IMPORT'
  | 'SPEC_AMBIGUITY'
  | 'TEST_DEFECT'
  | 'UNREPRODUCIBLE_RESOURCE';

export type AgentStageId =
  | 'ingest'
  | 'architect'
  | 'implement'
  | 'verify'
  | 'execute'
  | 'diagnose_repair'
  | 'experiment'
  | 'passport';

export type EngineMode = 'gemini-live' | 'external-fastapi';

export type CodeVersionMode = 'v2' | 'v1' | 'diff';

export type TwinViewMode = 'surface' | 'isoline' | 'phase';

export type CameraPreset = 'orbit' | 'top' | 'cross-section' | 'reset';

export interface PaperPageContent {
  pageNumber: number;
  sectionLabel: string;
  heading: string;
  leftColumn: string[];
  rightColumn: string[];
  equationCallout?: {
    label: string;
    latex: string;
    rendered: string;
    column: 'left' | 'right';
    anchorClaimId: string;
  };
  highlightClaimId?: string;
}

export interface PaperSymbol {
  symbol: string;
  name: string;
  domain: string;
  specifiedValue: string;
  role: string;
}

export interface AmbiguityItem {
  id: string;
  parameter: string;
  description: string;
  preregisteredRange: string;
  selectedDefault: string;
  sensitivityFinding: string;
  resolved: boolean;
}

export interface PaperClaim {
  id: string;
  code: string; // e.g., "#FL-02"
  title: string;
  section: string;
  pageNumber: number;
  column: number;
  line: number;
  equationLabel: string;
  equationDisplay: string;
  equationLatex: string;
  verdict: ClaimVerdict;
  summary: string;
  ambiguityLog: string;
  linkedFile: string;
  linkedLines: string;
  linkedTestId: string;
}

export interface PaperIR {
  title: string;
  authors: string;
  venue: string;
  year: number;
  filename: string;
  totalPages: number;
  abstract: string;
  twinType: TwinType;
  scopeDisclosure: string;
  isMutationStressTest: boolean;
  mutationNote?: string;
  symbols: PaperSymbol[];
  ambiguities: AmbiguityItem[];
  claims: PaperClaim[];
  pages: PaperPageContent[];
}

export interface CodeLineNote {
  line: number;
  text: string;
  tone: 'emerald' | 'crimson' | 'amber';
}

export interface CodeFileEntry {
  path: string;
  language: 'python' | 'json' | 'text';
  role: 'spec' | 'source' | 'test' | 'config';
  v1Code: string;
  v2Code: string;
  startLineOffset?: number;
  activeLineV2?: number;
  activeLineV1?: number;
  annotationV2?: CodeLineNote;
  annotationV1?: CodeLineNote;
}

export interface VerificationTestResult {
  id: string;
  tier: 1 | 2 | 3;
  tierLabel: 'SymPy Oracle' | 'Hypothesis Invariants' | 'Proxy Benchmark';
  name: string;
  status: TestStatus;
  residual: string;
  durationMs: number;
  assertionSummary: string;
  stdoutLog: string;
  errorSignatureHash?: string;
  claimId: string;
}

export interface RepairAuditEvent {
  id: string;
  attempt: number;
  stage: AgentStageId;
  status: 'FAILED' | 'PASSED' | 'RECOVERED' | 'HALTED';
  rootCause: RootCauseCategory;
  summary: string;
  diagnosis: string;
  selfRepair: string;
  improvementNote: string;
  errorSignatureHash: string;
  zeroTestWeakeningVerified: boolean;
  timestamp: string;
}

export interface StageTraceEntry {
  stage: AgentStageId;
  label: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'skipped';
  elapsedMs: number;
  timestamp: string;
  detail: string;
  agentBoundary: string;
}

export interface TwinParameterDef {
  key: string;
  label: string;
  symbol: string;
  min: number;
  max: number;
  step: number;
  defaultValue: number;
  unit?: string;
}

export interface TwinTelemetryConfig {
  twinType: TwinType;
  manifoldTitle: string;
  xLabel: string;
  yLabel: string;
  zLabel: string;
  parameters: TwinParameterDef[];
  defaultStep: number;
  faultStepIndex: number;
  faultLabel: string;
  oracleLabel: string;
  v2Label: string;
  codeFilePath: string;
  codeStartLine: number;
  equationShort: string;
}

export interface ReproductionRun {
  id: string;
  runNumber: string; // e.g. "Run #04"
  label: string; // e.g. "Run #04: Lin_et_al_Focal_Loss_Dense_Detection.pdf"
  status: RunStatus;
  elapsedSeconds: number;
  budgetSeconds: number;
  provenance: 'Illustrative example';
  modeLabel: string;
  createdAt: string;
  paper: PaperIR;
  twinConfig: TwinTelemetryConfig;
  files: CodeFileEntry[];
  tests: VerificationTestResult[];
  repairAudit: RepairAuditEvent[];
  stageTrace: StageTraceEntry[];
  limitations: string[];
  registeredAssumptions: string[];
  backendUrl?: string;
}

export interface TwinEvaluationSample {
  step: number;
  x: number;
  y: number;
  zOracle: number;
  zV2: number;
  zV1: number;
  zBaseline: number;
  divergence: number;
  coherencePct: number;
  withinTolerance: boolean;
  isV1Fault: boolean;
  activeReadoutPrimary: string;
  activeReadoutSecondary: string;
  activeCodeLineV2: number;
  activeCodeLineV1: number;
}
