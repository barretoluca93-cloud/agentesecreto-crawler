# Agente Secreto Crawler — design

## Direction
Operate: bancada de extração, precisa e silenciosa. Uma página, sem navegação de dashboard. Formulário amplo à esquerda, resultado de Markdown à direita; rodapé técnico enxuto. Identidade fornecida pelo usuário prevalece sobre invenções visuais.

## Tokens
Fundo grafite oklch(0.16 0.008 260); superfície oklch(0.19 0.008 260); texto oklch(0.97 0.003 260); secundário oklch(0.69 0.014 260). Azul principal #3B82F6 = oklch(0.623 0.214 259.815). Verde reservado a estados realmente confirmados; âmbar para motor não conectado.
Tipografia: Figtree para leitura/interface, JetBrains Mono para código e medições. Escala 12/14/16/20/32/42. Espaçamento base 4px, cantos 6 e 12px. Elevação por cor, não halos.

## Composition and states
Cabeçalho compacto com símbolo técnico de varredura (ícone, não logo oficial). Título claro com palavra Markdown em azul. Configuração agrupada; início em botão azul largo. Painel de saída tem abas Markdown/API n8n, estado vazio honesto e nenhum dado fictício. Enquanto processa, números vêm do motor e a barra representa páginas tentadas/encontradas, não previsão de conclusão.

## Accessibility and mobile
Foco visível, controles rotulados, abas e switches Radix, erro anunciado, reduzida animação. Mobile empilha configuração e resultados, nunca esconde a ação principal. Sem foto ou ilustração decorativa: o conteúdo é a ferramenta.
