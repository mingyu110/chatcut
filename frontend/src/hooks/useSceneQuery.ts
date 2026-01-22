import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { videosApi, Scene, SceneQueryResponse } from '../api/videos'
import { toast } from '../stores'

interface SceneQueryState {
  scenes: Scene[]
  query: string | null
  loading: boolean
  error: string | null
}

export function useSceneQuery(videoId: string) {
  const [state, setState] = useState<SceneQueryState>({
    scenes: [],
    query: null,
    loading: false,
    error: null,
  })

  const mutation = useMutation({
    mutationFn: (query: string) => videosApi.queryScenes(videoId, query),
    onMutate: () => {
      setState((prev) => ({ ...prev, loading: true, error: null }))
    },
    onSuccess: (data: SceneQueryResponse) => {
      setState({
        scenes: data.scenes,
        query: data.query,
        loading: false,
        error: null,
      })
      if (data.scenes.length === 0) {
        toast.info('No scenes found matching your query')
      } else {
        toast.success(`Found ${data.scenes.length} matching scenes`)
      }
    },
    onError: (error: Error) => {
      setState((prev) => ({
        ...prev,
        loading: false,
        error: error.message || 'Query failed',
      }))
      toast.error(error.message || 'Failed to search scenes')
    },
  })

  const search = (query: string) => {
    mutation.mutate(query)
  }

  const clear = () => {
    setState({
      scenes: [],
      query: null,
      loading: false,
      error: null,
    })
  }

  return {
    ...state,
    search,
    clear,
  }
}
