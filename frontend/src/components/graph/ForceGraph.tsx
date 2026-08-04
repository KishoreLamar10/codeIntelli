import { useEffect, useRef } from 'react'
import * as d3 from 'd3'
import type { GraphEdge, GraphNode, NodeType } from '../../types/graph'

export const NODE_COLORS: Record<NodeType, string> = {
  File: '#6366F1',
  Function: '#06B6D4',
  Class: '#10B981',
  Import: '#F59E0B',
  Repository: '#E2E8F0',
}

const CANVAS_THRESHOLD = 300

interface SimNode extends d3.SimulationNodeDatum, GraphNode {}
interface SimLink extends d3.SimulationLinkDatum<SimNode> {
  type: string
}

interface ForceGraphProps {
  nodes: GraphNode[]
  edges: GraphEdge[]
  width: number
  height: number
  searchQuery: string
  hotspotIds: Set<string>
  selectedId: string | null
  onNodeClick: (node: GraphNode) => void
}

function radiusFor(degree: number): number {
  return Math.max(5, Math.min(26, 5 + Math.sqrt(degree) * 4))
}

export function ForceGraph({
  nodes,
  edges,
  width,
  height,
  searchQuery,
  hotspotIds,
  selectedId,
  onNodeClick,
}: ForceGraphProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const stateRef = useRef<{
    simulation: d3.Simulation<SimNode, SimLink> | null
    simNodes: SimNode[]
    simLinks: SimLink[]
  }>({ simulation: null, simNodes: [], simLinks: [] })

  const useCanvas = nodes.length > CANVAS_THRESHOLD

  // Build/rebuild the simulation whenever the underlying node/edge set changes.
  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    container.innerHTML = ''

    const simNodes: SimNode[] = nodes.map((n) => ({ ...n }))
    const simLinks: SimLink[] = edges.map((e) => ({
      source: e.source,
      target: e.target,
      type: e.type,
    }))

    const simulation = d3
      .forceSimulation<SimNode>(simNodes)
      .force(
        'link',
        d3
          .forceLink<SimNode, SimLink>(simLinks)
          .id((d) => d.id)
          .distance(60)
          .strength(0.3),
      )
      .force('charge', d3.forceManyBody().strength(-180))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collide', d3.forceCollide<SimNode>((d) => radiusFor(d.degree) + 4))

    stateRef.current = { simulation, simNodes, simLinks }

    const query = searchQuery.trim().toLowerCase()
    const matches = (n: SimNode) => !query || n.label.toLowerCase().includes(query)

    if (useCanvas) {
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      canvas.style.width = `${width}px`
      canvas.style.height = `${height}px`
      container.appendChild(canvas)
      const ctx = canvas.getContext('2d')!

      let transform = d3.zoomIdentity

      function draw() {
        ctx.save()
        ctx.clearRect(0, 0, width, height)
        ctx.fillStyle = '#0A0A0F'
        ctx.fillRect(0, 0, width, height)
        ctx.translate(transform.x, transform.y)
        ctx.scale(transform.k, transform.k)

        ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)'
        ctx.lineWidth = 1
        for (const l of simLinks) {
          const s = l.source as SimNode
          const t = l.target as SimNode
          if (s.x == null || t.x == null) continue
          ctx.beginPath()
          ctx.moveTo(s.x, s.y!)
          ctx.lineTo(t.x, t.y!)
          ctx.stroke()
        }

        for (const n of simNodes) {
          if (n.x == null || n.y == null) continue
          const r = radiusFor(n.degree)
          const dimmed = !matches(n)
          ctx.globalAlpha = dimmed ? 0.1 : 1
          ctx.beginPath()
          ctx.arc(n.x, n.y, r, 0, Math.PI * 2)
          ctx.fillStyle = NODE_COLORS[n.type]
          ctx.fill()
          if (n.id === selectedId) {
            ctx.lineWidth = 2
            ctx.strokeStyle = '#ffffff'
            ctx.stroke()
          }
          if (hotspotIds.has(n.id)) {
            ctx.lineWidth = 2
            ctx.strokeStyle = '#F59E0B'
            ctx.beginPath()
            ctx.arc(n.x, n.y, r + 4, 0, Math.PI * 2)
            ctx.stroke()
          }
          ctx.globalAlpha = 1
        }
        ctx.restore()
      }

      simulation.on('tick', draw)

      d3.select(canvas).call(
        d3
          .zoom<HTMLCanvasElement, unknown>()
          .scaleExtent([0.2, 4])
          .on('zoom', (event) => {
            transform = event.transform
            draw()
          }),
      )

      d3.select(canvas).on('click', (event: MouseEvent) => {
        const [mx, my] = d3.pointer(event)
        const x = (mx - transform.x) / transform.k
        const y = (my - transform.y) / transform.k
        let closest: SimNode | null = null
        let closestDist = Infinity
        for (const n of simNodes) {
          if (n.x == null || n.y == null) continue
          const dist = Math.hypot(n.x - x, n.y - y)
          if (dist < radiusFor(n.degree) + 3 && dist < closestDist) {
            closest = n
            closestDist = dist
          }
        }
        if (closest) onNodeClick(closest)
      })

      return () => {
        simulation.stop()
      }
    }

    // SVG path (default, <=300 nodes)
    const svg = d3
      .select(container)
      .append('svg')
      .attr('width', width)
      .attr('height', height)
      .attr('viewBox', [0, 0, width, height])

    const g = svg.append('g')

    svg.call(
      d3
        .zoom<SVGSVGElement, unknown>()
        .scaleExtent([0.2, 4])
        .on('zoom', (event) => {
          g.attr('transform', event.transform)
        }),
    )

    const link = g
      .append('g')
      .attr('stroke', 'rgba(148, 163, 184, 0.25)')
      .selectAll('line')
      .data(simLinks)
      .join('line')
      .attr('stroke-width', 1)

    const node = g
      .append('g')
      .selectAll<SVGCircleElement, SimNode>('circle')
      .data(simNodes)
      .join('circle')
      .attr('r', (d) => radiusFor(d.degree))
      .attr('fill', (d) => NODE_COLORS[d.type])
      .style('cursor', 'pointer')
      .on('click', (_event, d) => onNodeClick(d))
      .call(
        d3
          .drag<SVGCircleElement, SimNode>()
          .on('start', (event, d) => {
            if (!event.active) simulation.alphaTarget(0.3).restart()
            d.fx = d.x
            d.fy = d.y
          })
          .on('drag', (event, d) => {
            d.fx = event.x
            d.fy = event.y
          })
          .on('end', (event, d) => {
            if (!event.active) simulation.alphaTarget(0)
            d.fx = null
            d.fy = null
          }),
      )

    node.append('title').text((d) => d.label)

    simulation.on('tick', () => {
      link
        .attr('x1', (d) => (d.source as SimNode).x!)
        .attr('y1', (d) => (d.source as SimNode).y!)
        .attr('x2', (d) => (d.target as SimNode).x!)
        .attr('y2', (d) => (d.target as SimNode).y!)

      node.attr('cx', (d) => d.x!).attr('cy', (d) => d.y!)
    })

    return () => {
      simulation.stop()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, edges, width, height, useCanvas])

  // Lightweight updates (search fade, selection ring, hotspot ring) without
  // rebuilding the simulation — SVG path only; canvas redraws every tick anyway.
  useEffect(() => {
    if (useCanvas) return
    const container = containerRef.current
    if (!container) return
    const query = searchQuery.trim().toLowerCase()

    d3.select(container)
      .selectAll<SVGCircleElement, SimNode>('circle')
      .attr('opacity', (d) => (!query || d.label.toLowerCase().includes(query) ? 1 : 0.1))
      .attr('stroke', (d) =>
        d.id === selectedId ? '#ffffff' : hotspotIds.has(d.id) ? '#F59E0B' : 'none',
      )
      .attr('stroke-width', (d) => (d.id === selectedId || hotspotIds.has(d.id) ? 2 : 0))
  }, [searchQuery, hotspotIds, selectedId, useCanvas])

  return <div ref={containerRef} style={{ width, height }} />
}
